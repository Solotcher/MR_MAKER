"""audio.io 계약 테스트 (FR-02-1/2, FR-05-2 출력 포맷)."""
from __future__ import annotations

import subprocess
import wave
from pathlib import Path

import imageio_ffmpeg
import numpy as np
import pytest

from studiostem.audio.io import AudioBuffer, decode, encode, metadata

SR = 44100
DUR = 2.0


def _sine_stereo_pcm16(path: Path, sr: int = SR, dur: float = DUR) -> None:
    t = np.arange(int(sr * dur)) / sr
    x = 0.5 * np.sin(2 * np.pi * 440.0 * t)
    audio = np.stack([x, np.roll(x, 50)], axis=0)
    pcm = (audio.T * 32767).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def _ffmpeg_convert(src: Path, dst: Path, codec: str) -> None:
    r = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-i", str(src),
                        "-c:a", codec, str(dst)], capture_output=True)
    assert r.returncode == 0, r.stderr[-300:].decode("utf-8", "replace")


@pytest.fixture(scope="module")
def sine_wav(tmp_path_factory) -> Path:
    p = tmp_path_factory.mktemp("audio") / "sine.wav"
    _sine_stereo_pcm16(p)
    return p


def test_decode_wav_roundtrip(sine_wav: Path) -> None:
    buf = decode(sine_wav)
    assert buf.sample_rate == SR
    assert buf.samples.dtype == np.float32
    assert buf.samples.ndim == 2 and buf.samples.shape[0] == 2
    n_expect = int(SR * DUR)
    assert abs(buf.samples.shape[1] - n_expect) < SR * 0.05
    assert 0.4 < float(np.abs(buf.samples).max()) < 0.6


def test_decode_24bit_and_32bit_wav(sine_wav: Path, tmp_path: Path) -> None:
    w24 = tmp_path / "sine24.wav"
    w32 = tmp_path / "sine32.wav"
    _ffmpeg_convert(sine_wav, w24, "pcm_s24le")
    _ffmpeg_convert(sine_wav, w32, "pcm_f32le")
    for w in (w24, w32):
        buf = decode(w)
        assert buf.sample_rate == SR
        n_expect = int(SR * DUR)
        assert abs(buf.samples.shape[1] - n_expect) < SR * 0.05


def test_decode_mp3_m4a_ogg_flac(sine_wav: Path, tmp_path: Path) -> None:
    cases = {"sine.mp3": "libmp3lame", "sine.m4a": "aac",
             "sine.ogg": "libvorbis", "sine.flac": "flac"}
    for name, codec in cases.items():
        f = tmp_path / name
        _ffmpeg_convert(sine_wav, f, codec)
        buf = decode(f)
        assert buf.sample_rate == SR, name
        assert abs(buf.samples.shape[1] / SR - DUR) < 0.1, name


def test_metadata(sine_wav: Path, tmp_path: Path) -> None:
    md = metadata(sine_wav)
    assert abs(md.duration_s - DUR) < 0.1
    assert md.sample_rate == SR
    assert md.channels == 2
    mp3 = tmp_path / "sine.mp3"
    _ffmpeg_convert(sine_wav, mp3, "libmp3lame")
    md2 = metadata(mp3)
    assert abs(md2.duration_s - DUR) < 0.2
    assert isinstance(md2.bitrate_kbps, int) and md2.bitrate_kbps > 0


def test_metadata_48khz(sine_wav: Path, tmp_path: Path) -> None:
    """FR-02-2: 코덱 상세 괄호가 붙은 스트림 라인에서도 샘플레이트를 읽는다."""
    w48 = tmp_path / "sine48.wav"
    r = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-i", str(sine_wav),
                        "-ar", "48000", str(w48)], capture_output=True)
    assert r.returncode == 0
    assert metadata(w48).sample_rate == 48000


def test_metadata_mono(sine_wav: Path, tmp_path: Path) -> None:
    m = tmp_path / "mono.wav"
    r = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-i", str(sine_wav),
                        "-ac", "1", str(m)], capture_output=True)
    assert r.returncode == 0
    assert metadata(m).channels == 1


def test_decode_mono_and_engine_upmix(sine_wav: Path, tmp_path: Path) -> None:
    from studiostem.separation.engine import ensure_stereo
    m = tmp_path / "mono.wav"
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-i", str(sine_wav),
                    "-ac", "1", str(m)], capture_output=True)
    buf = decode(m)
    assert buf.samples.shape[0] == 1, "디코드는 원본 채널을 보존(FR-02-2)"
    stereo = ensure_stereo(buf)
    assert stereo.samples.shape[0] == 2, "엔진 입력은 스테레오로 업믹스"


def test_encode_formats(sine_wav: Path, tmp_path: Path) -> None:
    buf = decode(sine_wav)
    for name in ("out.wav", "out.flac", "out.mp3"):
        out = tmp_path / name
        assert encode(buf, out) == out
        back = decode(out)
        assert back.sample_rate == SR
        assert abs(back.samples.shape[1] / SR - DUR) < 0.1, name


def test_encode_unsupported_ext(tmp_path: Path) -> None:
    buf = AudioBuffer(samples=np.zeros((2, 10), dtype=np.float32), sample_rate=SR)
    with pytest.raises(ValueError):
        encode(buf, tmp_path / "out.xyz")


def test_decode_unsupported_ext(tmp_path: Path) -> None:
    p = tmp_path / "noise.xyz"
    p.write_bytes(b"\x00\x01")
    with pytest.raises(ValueError):
        decode(p)

# ── 영상 컨테이너 입력 (2026-11-28-video-audio-extract Task 1) ────────────────

def _make_mp4(path: Path, with_audio: bool = True) -> None:
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [exe, "-hide_banner", "-loglevel", "error", "-y"]
    if with_audio:
        cmd += ["-f", "lavfi", "-i", "sine=frequency=440:duration=1"]
    cmd += ["-f", "lavfi", "-i", "testsrc=size=64x64:rate=10:duration=1"]
    if with_audio:
        cmd += ["-c:v", "mpeg4", "-c:a", "aac", "-shortest", str(path)]
    else:
        cmd += ["-c:v", "mpeg4", str(path)]
    subprocess.run(cmd, check=True)


def test_decode_video_file(tmp_path: Path) -> None:
    mp4 = tmp_path / "clip.mp4"
    _make_mp4(mp4)
    buf = decode(mp4)
    assert buf.sample_rate == 44100
    assert abs(buf.samples.shape[1] / 44100 - 1.0) < 0.2, "1초 오디오 트랙"


def test_decode_video_uppercase_ext(tmp_path: Path) -> None:
    mp4 = tmp_path / "CLIP.MP4"
    _make_mp4(mp4)
    assert decode(mp4).samples.shape[1] > 0, "대문자 확장자도 허용"


def test_metadata_video(tmp_path: Path) -> None:
    mp4 = tmp_path / "c.mp4"
    _make_mp4(mp4)
    assert 0.5 < metadata(mp4).duration_s < 1.5


def test_decode_video_without_audio_fails_clearly(tmp_path: Path) -> None:
    mp4 = tmp_path / "mute.mp4"
    _make_mp4(mp4, with_audio=False)
    with pytest.raises(RuntimeError, match="디코딩 실패"):
        decode(mp4)


def test_video_exts_member() -> None:
    from studiostem.audio.io import SUPPORTED_EXTS, VIDEO_EXTS
    assert {".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v"} <= SUPPORTED_EXTS
    assert ".mp3" in SUPPORTED_EXTS and ".mp4" in VIDEO_EXTS

# ── 영상 → mp3 추출 (Task 2: extract_audio) ───────────────────────────────────

def test_extract_audio_to_mp3(tmp_path: Path) -> None:
    from studiostem.audio.io import extract_audio
    mp4 = tmp_path / "clip.mp4"
    _make_mp4(mp4)
    out = extract_audio(mp4, tmp_path / "clip.mp3")
    assert out.exists() and out.suffix == ".mp3"
    buf = decode(out)
    assert abs(buf.samples.shape[1] / 44100 - 1.0) < 0.3


def test_extract_audio_overwrites_existing(tmp_path: Path) -> None:
    from studiostem.audio.io import extract_audio
    mp4 = tmp_path / "c.mp4"
    _make_mp4(mp4)
    out = tmp_path / "c.mp3"
    out.write_bytes(b"old")
    extract_audio(mp4, out)
    assert out.stat().st_size > 1000, "-y 덮어쓰기"


def test_extract_audio_rejects_non_video(tmp_path: Path) -> None:
    from studiostem.audio.io import extract_audio
    with pytest.raises(ValueError, match="영상"):
        extract_audio(tmp_path / "a.mp3", tmp_path / "a_out.mp3")

def test_extract_audio_without_audio_fails_clearly(tmp_path: Path) -> None:
    """무음 영상 → 명확한 RuntimeError(회귀 방지 — 리뷰 보류 항목)."""
    from studiostem.audio.io import extract_audio
    mp4 = tmp_path / "mute.mp4"
    _make_mp4(mp4, with_audio=False)
    with pytest.raises(RuntimeError, match="음원 추출 실패"):
        extract_audio(mp4, tmp_path / "mute.mp3")
