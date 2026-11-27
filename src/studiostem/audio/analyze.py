"""출력 무결성 검사 (NFR-02: 무음/클리핑 자동 판정)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from studiostem.audio.io import AudioBuffer

SILENCE_DBFS = -60.0          # RMS가 이 값 미만이면 무음 판정
CLIP_LEVEL = 0.999            # |표본| 기준값
CLIPPING_RATIO_THRESHOLD = 0.001  # 포화 표본 비율이 이 값을 넘으면 심한 클리핑(NFR-02)


@dataclass(frozen=True)
class IntegrityReport:
    rms_dbfs: float
    peak_dbfs: float
    is_silent: bool
    clipping_ratio: float


def _dbfs(amplitude: float) -> float:
    return 20.0 * float(np.log10(max(amplitude, 1e-12)))


def check_integrity(buf: AudioBuffer) -> IntegrityReport:
    """MR/스템 출력의 무음·클리핑을 판정한다. 개별 스템이 아닌 믹스 출력에 적용."""
    x = buf.samples.astype(np.float64)
    if x.size == 0:
        return IntegrityReport(rms_dbfs=-240.0, peak_dbfs=-240.0,
                               is_silent=True, clipping_ratio=0.0)
    rms = float(np.sqrt(np.mean(np.square(x))))
    peak = float(np.abs(x).max())
    clipping_ratio = float(np.mean(np.abs(x) >= CLIP_LEVEL))
    return IntegrityReport(
        rms_dbfs=_dbfs(rms),
        peak_dbfs=_dbfs(peak),
        is_silent=_dbfs(rms) < SILENCE_DBFS,
        clipping_ratio=clipping_ratio,
    )
