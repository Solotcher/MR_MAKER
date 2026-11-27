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
