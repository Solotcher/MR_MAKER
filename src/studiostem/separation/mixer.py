"""MR 합성기: 스템 재합성 + 피크 노멀라이제이션 (FR-03-1, FR-05-2)."""
from __future__ import annotations

import numpy as np

from studiostem.audio.io import AudioBuffer

PEAK_TARGET_DBFS = -1.0


def synthesize_mr(stems: dict[str, AudioBuffer], exclude: set[str],
                  normalize: bool = True, vocal_ratio: float = 0.0) -> AudioBuffer:
    """exclude에 없는 스템을 표본 합으로 믹싱한다.

    2stem 모드에서 exclude={"vocals"}면 instrumental 스템과 동일 결과가 된다.
    vocal_ratio(0~1): 제외된 보컬을 비율만큼 가산한다(백보컬 잔류). 보컬이
    exclude에 없으면 무시(이미 100%). normalize=True: 피크를 -1.0 dBFS로 스케일.
    """
    keys = [k for k in stems if k not in exclude]
    if not keys:
        raise ValueError("제외 설정이 모든 스템을 제거합니다")
    rates = {s.sample_rate for s in stems.values()}
    if len(rates) > 1:
        raise ValueError(f"스템 간 샘플레이트 불일치: {sorted(rates)}")
    n = max(s.samples.shape[1] for s in stems.values())
    mix = np.zeros_like(stems[keys[0]].samples, shape=(stems[keys[0]].samples.shape[0], n))
    for k in keys:
        a = stems[k].samples
        if a.shape[1] < n:  # 짧은 스템은 0 패딩 후 합산
            a = np.pad(a, ((0, 0), (0, n - a.shape[1])))
        mix += a
    if vocal_ratio and "vocals" in exclude and "vocals" in stems:
        v = stems["vocals"].samples
        if v.shape[1] < n:
            v = np.pad(v, ((0, 0), (0, n - v.shape[1])))
        mix += v * float(vocal_ratio)
    if normalize:
        peak = float(np.abs(mix).max())
        if peak > 0:
            mix = mix * (10.0 ** (PEAK_TARGET_DBFS / 20.0) / peak)
    return AudioBuffer(samples=np.asarray(mix, dtype=np.float32),
                       sample_rate=stems[keys[0]].sample_rate)
