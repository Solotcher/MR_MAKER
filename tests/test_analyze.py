"""audio.analyze 계약 테스트 (NFR-02 무결성 검사)."""
from __future__ import annotations

import numpy as np

from studiostem.audio.io import AudioBuffer
from studiostem.audio.analyze import check_integrity

SR = 44100


def test_integrity_silence() -> None:
    buf = AudioBuffer(np.zeros((2, SR), np.float32), SR)
    r = check_integrity(buf)
    assert r.is_silent
    assert r.clipping_ratio == 0.0


def test_integrity_clean_sine() -> None:
    t = np.arange(SR) / SR
    x = 0.25 * np.sin(2 * np.pi * 440 * t)  # 피크 ≈ -12 dBFS
    buf = AudioBuffer(np.stack([x, x]).astype(np.float32), SR)
    r = check_integrity(buf)
    assert not r.is_silent
    assert r.clipping_ratio == 0.0
    assert -13.0 < r.peak_dbfs < -11.0


def test_integrity_clipped() -> None:
    t = np.arange(SR) / SR
    x = np.clip(3.0 * np.sin(2 * np.pi * 440 * t), -1.0, 1.0)  # 절반 이상 포화
    buf = AudioBuffer(np.stack([x, x]).astype(np.float32), SR)
    r = check_integrity(buf)
    assert r.clipping_ratio > 0.001
    assert not r.is_silent


def test_integrity_nan() -> None:
    x = np.zeros((2, SR), np.float32)
    x[0, 100] = np.float32("nan")  # FP16 부작용 시나리오(NFR-02)
    buf = AudioBuffer(x, SR)
    r = check_integrity(buf)
    assert r.has_nan
