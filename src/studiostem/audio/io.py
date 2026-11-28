"""FFmpeg 기반 오디오 디코딩/인코딩/메타데이터.

FR-02-1 지원 포맷(WAV/MP3/FLAC/M4A/OGG)을 ffmpeg 단일 경로로 처리한다.
imageio-ffmpeg가 번들한 정적 ffmpeg.exe만 사용하며(ffprobe 없음), 메타데이터는
`ffmpeg -i`의 stderr를 파싱한다. 파이프 기반이라 임시 파일을 만들지 않는다(NFR-03).
"""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import imageio_ffmpeg
import numpy as np

AUDIO_EXTS = frozenset({".wav", ".mp3", ".flac", ".m4a", ".ogg"})
VIDEO_EXTS = frozenset({".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v"})
SUPPORTED_EXTS = AUDIO_EXTS | VIDEO_EXTS  # 영상은 decode/extract에서 오디오 트랙만 사용
ENCODABLE_EXTS = {".wav", ".mp3", ".flac"}


@dataclass(frozen=True)
class AudioBuffer:
    """float32 PCM 스테레오/모노 버퍼. samples 형상 (channels, n)."""

    samples: np.ndarray
    sample_rate: int


@dataclass(frozen=True)
class AudioMetadata:
    duration_s: float
    sample_rate: int
    channels: int
    bitrate_kbps: int | None


def _ffmpeg() -> str:
    return imageio_ffmpeg.get_ffmpeg_exe()


def _check_supported(path: Path) -> None:
    if path.suffix.lower() not in SUPPORTED_EXTS:
        raise ValueError(f"지원하지 않는 입력 포맷: {path.suffix} ({path.name})")


def _channels_from_layout(layout: str) -> int:
    low = layout.strip().lower()
    if low == "mono":
        return 1
    if low == "stereo":
        return 2
    nums = re.findall(r"\d+", low)
    return sum(int(x) for x in nums) if nums else 2  # "5.1" → 6, "2.1" → 3


def _probe(path: Path) -> AudioMetadata:
    r = subprocess.run([_ffmpeg(), "-hide_banner", "-i", str(path)],
                       capture_output=True)  # 출력 파일 없이 -i만: 종료코드 1이 정상
    text = r.stderr.decode("utf-8", errors="replace")
    m = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", text)
    if not m:
        raise RuntimeError(f"오디오 정보를 읽을 수 없습니다: {path}\n{text[-200:]}")
    duration = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
    # 코덱 상세 괄호가 뒤따르는 스트림 라인("Audio: pcm_s16le ([1]...), 48000 Hz, mono, ...") 대응
    sm = re.search(r"Audio:\s*[^,]+,\s*(\d+)\s*Hz,\s*([a-zA-Z0-9.]+)", text)
    sample_rate = int(sm[1]) if sm else 44100
    channels = _channels_from_layout(sm[2]) if sm else 2
    bm = re.search(r"bitrate:\s*(\d+)\s*kb/s", text)
    bitrate = int(bm[1]) if bm else None
    return AudioMetadata(duration_s=duration, sample_rate=sample_rate,
                         channels=channels, bitrate_kbps=bitrate)


def metadata(path: Path) -> AudioMetadata:
    """입력 파일의 재생 시간/샘플레이트/채널/비트레이트를 반환한다(FR-02-2)."""
    _check_supported(Path(path))
    return _probe(Path(path))


def decode(path: Path, target_sr: int = 44100) -> AudioBuffer:
    """오디오 파일을 float32 PCM으로 디코딩하고 target_sr로 리샘플링한다."""
    path = Path(path)
    _check_supported(path)
    channels = _probe(path).channels
    r = subprocess.run(
        [_ffmpeg(), "-hide_banner", "-loglevel", "error",
         "-i", str(path), "-vn",
         "-f", "f32le", "-acodec", "pcm_f32le",
         "-ar", str(target_sr), "-ac", str(channels),
         "pipe:1"],
        capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(f"디코딩 실패: {path.name}\n{r.stderr[-300:].decode('utf-8', 'replace')}")
    data = np.frombuffer(r.stdout, dtype="<f4")
    n = data.size // channels
    samples = data[: n * channels].reshape(n, channels).T.copy()  # (channels, n)
    return AudioBuffer(samples=samples, sample_rate=target_sr)


def encode(buf: AudioBuffer, path: Path, mp3_kbps: int = 320) -> Path:
    """버퍼를 확장자가 가리키는 포맷(wav|mp3|flac)으로 인코딩한다(FR-05-2)."""
    path = Path(path)
    if path.suffix.lower() not in ENCODABLE_EXTS:
        raise ValueError(f"지원하지 않는 출력 포맷: {path.suffix} ({path.name})")
    channels, _ = buf.samples.shape
    pcm = np.ascontiguousarray(buf.samples.T, dtype="<f4").tobytes()
    args = ["-hide_banner", "-loglevel", "error", "-y",
            "-f", "f32le", "-ar", str(buf.sample_rate), "-ac", str(channels),
            "-i", "pipe:0"]
    if path.suffix.lower() == ".mp3":
        args += ["-c:a", "libmp3lame", "-b:a", f"{mp3_kbps}k"]
    args += [str(path)]
    path.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([_ffmpeg(), *args], input=pcm, capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(f"인코딩 실패: {path.name}\n{r.stderr[-300:].decode('utf-8', 'replace')}")
    return path


def extract_audio(video: Path, out: Path, mp3_kbps: int = 320) -> Path:
    """영상 파일에서 오디오 트랙만 mp3로 저장한다(설계 B). out은 전체 경로."""
    video, out = Path(video), Path(out)
    if video.suffix.lower() not in VIDEO_EXTS:
        raise ValueError(f"영상 파일이 아닙니다: {video.name}")
    out.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([_ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                        "-i", str(video), "-vn",
                        "-c:a", "libmp3lame", "-b:a", f"{mp3_kbps}k", str(out)],
                       capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(
            f"음원 추출 실패: {video.name}\n{r.stderr[-300:].decode('utf-8', 'replace')}")
    return out
