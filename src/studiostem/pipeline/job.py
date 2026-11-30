"""작업 데이터 모델 (FR-02-3 대기열 항목)."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Callable

from studiostem.audio.io import AudioBuffer
from studiostem.separation.engine import Device


class JobStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"


SeparationFn = Callable[[AudioBuffer, str, Device], dict[str, AudioBuffer]]
"""separate()의 주입 계약 — 테스트에서 fake 분리기로 대체한다."""


@dataclass
class Job:
    source: Path
    mode: str                  # "2stem" | "6stem"
    exclude: set[str]          # MR 재합성 제외 스템(FR-03-1)
    output_dir: Path
    formats: tuple[str, ...]   # "wav"|"mp3"|"flac" 조합(FR-05-2)
    normalize: bool = True
    vocal_ratio: float = 0.0  # 백보컬 잔류 비율(0~1) — 제외된 보컬을 비율만큼 가산
    stage: str = ""  # 현재 변환 단계: ""|분리|MR 합성|전사 (워커만 기록)
    transcribe_formats: tuple[str, ...] = ()  # 분리 후 전사 단계 실행 여부("midi"|"musicxml")
    quantize: str = "none"                    # 전사 양자화(FR-04-2): none|8th|16th
    status: JobStatus = JobStatus.QUEUED
    progress: float = 0.0      # 0.0~1.0
    error: str | None = None
    outputs: tuple[Path, ...] = ()
    reprocessed: bool = False  # NFR-02 자동 재처리 발생 여부(토스트용)
    cancelled: bool = False    # 런타임 취소 플래그(협동 취소, FR-02-3)
    notices: list = field(default_factory=list)  # 엔진 폴백 알림(FR-01-3 토스트 경유)
    info: str = ""             # FR-02-2 메타데이터 요약(등록 시 채움)
    # 런타임 전용: 마지막 분리 스템(뷰어/플레이어 로드용, 디스크 미기록).
    # 메모리 비고: 6-stem 4분곡 기준 약 170MB — 대기열이 길어지면 마지막 작업만 유지할 것.
    stems: dict | None = None
