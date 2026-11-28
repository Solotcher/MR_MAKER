"""separation.mixer 계약 테스트 (FR-03-1 재합성, FR-05-2 노멀라이즈)."""
from __future__ import annotations

import numpy as np
import pytest

from studiostem.audio.io import AudioBuffer
from studiostem.separation.engine import STEMS_6
from studiostem.separation.mixer import synthesize_mr

SR = 44100
N = 512


def _stem(value: float, n: int = N) -> AudioBuffer:
    return AudioBuffer(samples=np.full((2, n), value, dtype=np.float32), sample_rate=SR)


def test_mr_sums_non_excluded_stems() -> None:
    vocals = _stem(0.1)
    instrumental = _stem(0.2)
    mr = synthesize_mr({"vocals": vocals, "instrumental": instrumental},
                       {"vocals"}, normalize=False)
    assert np.allclose(mr.samples, instrumental.samples)


def test_mr_exclude_guitar() -> None:
    values = {"vocals": 0.1, "drums": 0.2, "bass": 0.3, "guitar": 0.4,
              "piano": 0.5, "other": 0.6}
    stems = {k: _stem(v) for k, v in values.items()}
    mr = synthesize_mr(stems, {"vocals", "guitar"}, normalize=False)
    expect = values["drums"] + values["bass"] + values["piano"] + values["other"]
    assert np.allclose(mr.samples, expect)
    assert mr.sample_rate == SR


def test_mr_no_stems_left_raises() -> None:
    stems = {"vocals": _stem(0.1)}
    with pytest.raises(ValueError):
        synthesize_mr(stems, {"vocals"}, normalize=False)


def test_mr_sample_rate_mismatch_raises() -> None:
    stems = {"a": _stem(0.1), "b": AudioBuffer(np.zeros((2, N), np.float32), 48000)}
    with pytest.raises(ValueError):
        synthesize_mr(stems, set(), normalize=False)


def test_mr_normalize_peak_to_minus_1dbfs() -> None:
    stems = {k: _stem(0.1) for k in STEMS_6}
    mr = synthesize_mr(stems, {"vocals", "guitar", "piano", "drums", "bass"},
                       normalize=True)  # other만: peak 0.1
    peak = float(np.abs(mr.samples).max())
    peak_dbfs = 20.0 * np.log10(peak)
    assert abs(peak_dbfs - (-1.0)) < 0.01

# ── 보컬 잔류 비율 (2026-11-28-vocal-ratio Task 1) ────────────────────────────

def _two_stems() -> dict:
    return {"vocals": _stem(0.1), "instrumental": _stem(0.2)}


def test_mr_ratio_zero_is_current() -> None:
    mr = synthesize_mr(_two_stems(), {"vocals"}, normalize=False, vocal_ratio=0.0)
    assert np.array_equal(mr.samples, _stem(0.2).samples)


def test_mr_ratio_blend() -> None:
    mr = synthesize_mr(_two_stems(), {"vocals"}, normalize=False, vocal_ratio=0.5)
    assert np.allclose(mr.samples, _stem(0.2 + 0.05).samples)


def test_mr_ratio_full_is_full_mix() -> None:
    mr = synthesize_mr(_two_stems(), {"vocals"}, normalize=False, vocal_ratio=1.0)
    assert np.allclose(mr.samples, _stem(0.3).samples)


def test_mr_ratio_ignored_when_vocals_included() -> None:
    mr = synthesize_mr(_two_stems(), set(), normalize=False, vocal_ratio=0.5)
    assert np.allclose(mr.samples, _stem(0.3).samples), "포함 보컬은 100% 그대로"


def test_mr_ratio_without_vocals_key_no_crash() -> None:
    only = {"instrumental": _stem(0.2)}
    mr = synthesize_mr(only, {"vocals"}, normalize=False, vocal_ratio=0.3)
    assert np.array_equal(mr.samples, only["instrumental"].samples)
