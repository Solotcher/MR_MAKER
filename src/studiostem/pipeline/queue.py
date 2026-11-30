"""배치 대기열: 순수 처리 로직(process_job) + Qt 어댑터(BatchQueue).

FR-02-3 일괄 처리/취소/재시도/우선순위, NFR-02 무결성 자동 재처리.
process_job은 Qt에 의존하지 않는 순수 함수이고, BatchQueue는 이를
단일 워커 스레드(QThreadPool maxThreadCount=1)에서 순차 실행만 한다.
"""
from __future__ import annotations

import time
from typing import Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from studiostem.audio.analyze import CLIPPING_RATIO_THRESHOLD, check_integrity
from studiostem.audio.io import AudioBuffer, decode, encode
from studiostem.pipeline.job import Job, JobStatus, SeparationFn
from studiostem.pipeline.naming import build_output_name
from studiostem.separation.engine import Device, detect_devices, separate


def _integrity_bad(report) -> bool:
    """NFR-02 판정: 무음, 심한 클리핑, NaN 중 하나라도 있으면 불량."""
    return (report.is_silent or report.has_nan
            or report.clipping_ratio > CLIPPING_RATIO_THRESHOLD)


def _default_separate(job: Job, on_update: Callable[[], None] | None = None) -> SeparationFn:
    """프로덕션 분리기: separate()에 진행률/알림 콜백을 연결한다(분리 구간 0~0.9)."""

    def sep(buf: AudioBuffer, mode: str, device: Device) -> dict[str, AudioBuffer]:
        def _prog(p: float) -> None:
            job.progress = p * 0.9
            if on_update:
                on_update()

        return separate(buf, mode, device, on_progress=_prog,
                        on_notice=lambda m: job.notices.append(m))

    return sep


def process_job(job: Job, device: Device, cancel: Callable[[], bool],
                infer: SeparationFn | None = None,
                on_update: Callable[[], None] | None = None) -> None:
    """작업 하나를 끝까지 처리한다. 실패는 raise하지 않고 job.status에 기록한다(FR-02-3).

    흐름: decode → separate → synthesize_mr → check_integrity →
    (무음|클리핑 && device가 CPU 아님) → CPU 1회 재실행 후 재검사(NFR-02) →
    formats 전부 encode. 취소 요청 시 CANCELLED로 중단한다.
    """
    def _cancelled() -> bool:
        return cancel() or job.cancelled

    try:
        job.status = JobStatus.RUNNING
        if _cancelled():
            job.status = JobStatus.CANCELLED
            return
        buf = decode(job.source)
        job.stage = "분리"
        if _cancelled():
            job.status = JobStatus.CANCELLED
            return
        sep = infer or _default_separate(job, on_update)
        stems = sep(buf, job.mode, device)
        job.stems = stems
        if _cancelled():
            job.status = JobStatus.CANCELLED
            return
        mr = synthesize_mr_with(stems, job)
        job.stage = "MR 합성"
        report = check_integrity(mr)
        if (_integrity_bad(report) and device.backend != "cpu"):
            # NFR-02: 오류 판정 → CPU 정밀 모드로 자동 재처리 1회
            cpu = Device("cpu", -1, "CPU")
            job.stage = "분리"  # 재처리 중 표시가 거짓("MR 합성")이 되지 않게
            stems = sep(buf, job.mode, cpu)
            if _cancelled():
                job.status = JobStatus.CANCELLED
                return
            job.stems = stems  # 재처리 결과로 교체(전사/뷰어가 무음 DML 스템을 쓰지 않도록)
            mr = synthesize_mr_with(stems, job)
            report = check_integrity(mr)
            job.reprocessed = True
        if _integrity_bad(report):
            job.status = JobStatus.FAILED
            job.error = "출력 무결성 검사 실패(무음/클리핑/NaN) — CPU 재처리 후에도 동일"
            return
        if _cancelled():
            job.status = JobStatus.CANCELLED
            return
        outputs: list[Path] = []
        base = build_output_name(job.source, None)
        ratio = job.vocal_ratio
        mr_base = f"{base}_v{round(ratio * 100)}" if ratio > 0 else base
        for fmt in job.formats:
            outputs.append(encode(mr, job.output_dir / f"{mr_base}.{fmt}"))
        if job.mode == "6stem":
            # FR-05-2 개별 스템 내보내기: {원본파일명}_{트랙명}.wav
            for name, sbuf in stems.items():
                outputs.append(encode(sbuf, job.output_dir /
                                      f"{build_output_name(job.source, name)}.wav"))
        job.outputs = tuple(outputs)
        job.progress = 1.0
        job.status = JobStatus.DONE
    except Exception as e:  # noqa: BLE001 — 개별 실패는 큐 전체를 중단시키지 않는다
        job.status = JobStatus.FAILED
        job.error = f"{type(e).__name__}: {e}"[:300]


def synthesize_mr_with(stems: dict[str, AudioBuffer], job: Job) -> AudioBuffer:
    """Job 옵션(exclude, normalize, vocal_ratio)으로 MR을 합성한다."""
    from studiostem.separation.mixer import synthesize_mr
    return synthesize_mr(stems, job.exclude, job.normalize, job.vocal_ratio)


def _default_transcribe() -> Callable:
    """프로덕션 전사기: transcribe_stems에 진행률/알림 콜백을 연결한다."""
    from studiostem.transcribe.engine import transcribe_stems

    def engine(stems, quantize, on_progress=None, on_notice=None):
        return transcribe_stems(stems, quantize=quantize,
                                on_progress=on_progress, on_notice=on_notice)

    return engine


def process_transcribe_job(job: Job, cancel: Callable[[], bool],
                           engine_fn: Callable | None = None,
                           on_update: Callable[[], None] | None = None) -> None:
    """분리 완료된 작업의 스템을 MIDI/MusicXML로 전사한다(FR-04).

    job.stems가 필요하고, 산출물은 job.outputs에 확장된다. 실패는 raise하지
    않고 job.status에 기록한다(FR-02-3). 전사 중에도 RUNNING/진행률을 반영해
    취소·진행 표시가 동작하게 한다.
    """
    def _cancelled() -> bool:
        return cancel() or job.cancelled

    try:
        if not job.stems:
            job.status = JobStatus.FAILED
            job.error = "전사 대상 스템이 없습니다(분리 결과 유지 실패)"
            return
        job.status = JobStatus.RUNNING
        job.progress = 0.0
        job.stage = "전사"
        if on_update:
            on_update()
        if _cancelled():
            job.status = JobStatus.CANCELLED
            return
        engine = engine_fn or _default_transcribe()

        def _prog(p: float) -> None:
            job.progress = p
            if on_update:
                on_update()

        result = engine(job.stems, job.quantize,
                        on_progress=_prog,
                        on_notice=lambda m: job.notices.append(m))
        if _cancelled():
            job.status = JobStatus.CANCELLED
            return
        outs = list(job.outputs)
        from studiostem.transcribe.midi_out import write_midi_files, write_musicxml
        outs.extend(write_midi_files(result, job.source, job.output_dir))
        if "musicxml" in job.transcribe_formats:
            xml = write_musicxml(result, job.source, job.output_dir)
            if xml is not None:
                outs.append(xml)
            else:
                job.notices.append("MusicXML 변환 실패 — MIDI 산출물은 정상입니다")
        job.outputs = tuple(dict.fromkeys(outs))
        job.progress = 1.0
        job.status = JobStatus.DONE
    except Exception as e:  # noqa: BLE001 — 실패해도 큐는 지속(FR-02-3)
        job.status = JobStatus.FAILED
        job.error = f"{type(e).__name__}: {e}"[:300]


class _Worker(QRunnable):
    def __init__(self, queue: "BatchQueue") -> None:
        super().__init__()
        self._q = queue

    def run(self) -> None:
        self._q._run_pending()


class BatchQueue(QObject):
    job_updated = Signal(int)   # row
    jobs_reset = Signal()
    notice = Signal(str)        # 폴백/재처리/실패 알림(Task 8 토스트가 소비)

    def __init__(self, device: Device | None = None,
                 infer: SeparationFn | None = None,
                 transcribe_engine: Callable | None = None) -> None:
        super().__init__()
        self._jobs: list[Job] = []
        self._device = device
        self._infer = infer
        self._transcribe_engine = transcribe_engine
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)  # 순차 처리(FR-02-3)
        self.progress_interval_s = 0.5  # 진행률 발신 스로틀(PRD §6-2)

    @property
    def jobs(self) -> list[Job]:
        return self._jobs

    def add(self, job: Job) -> int:
        self._jobs.append(job)
        self.jobs_reset.emit()
        return len(self._jobs) - 1

    def move(self, row: int, delta: int) -> None:
        """대기 중인 작업의 우선순위를 ±이동한다(FR-02-3)."""
        if not (0 <= row < len(self._jobs)):
            return
        job = self._jobs[row]
        target = row + delta
        if job.status != JobStatus.QUEUED or not (0 <= target < len(self._jobs)):
            return
        other = self._jobs[target]
        if other.status != JobStatus.QUEUED:
            return
        self._jobs[row], self._jobs[target] = other, job
        self.jobs_reset.emit()

    def cancel(self, row: int) -> None:
        job = self._jobs[row]
        if job.status == JobStatus.QUEUED:
            job.status = JobStatus.CANCELLED
            row = self._row_of(job); (self.job_updated.emit(row) if row >= 0 else None)
        elif job.status == JobStatus.RUNNING:
            job.cancelled = True  # 협동 취소: 다음 단계 경계에서 CANCELLED로 전환

    def retry(self, row: int) -> None:
        job = self._jobs[row]
        if job.status in (JobStatus.FAILED, JobStatus.CANCELLED):
            job.status = JobStatus.QUEUED
            job.error = None
            job.stage = ""  # 재시도 — 단계 표시 리셋
            if not job.stems:  # 전사 재시도면 기존 WAV 산출물 목록 유지
                job.outputs = ()
            job.progress = 0.0
            job.reprocessed = False
            job.cancelled = False
            self.jobs_reset.emit()
            self.start()  # 유휴 상태에서도 재시도가 실제로 실행되도록

    def remove(self, row: int) -> None:
        """대기열에서 작업을 제거한다. RUNNING은 거부(먼저 취소 필요)."""
        if not (0 <= row < len(self._jobs)):
            return  # 무선택 Delete(-1) 등 — 최신 작업 오삭제 방지
        job = self._jobs[row]
        if job.status == JobStatus.RUNNING:
            return  # 조용히 무시 — UI도 RUNNING 행은 비활성화한다
        job.stems = None  # 스템 메모리 즉시 해제
        self._jobs.pop(row)
        self.jobs_reset.emit()

    def clear(self) -> None:
        """RUNNING을 남기고 전부 제거한다(대기열 비우기)."""
        keep = [j for j in self._jobs if j.status == JobStatus.RUNNING]
        for j in self._jobs:
            if j.status != JobStatus.RUNNING:
                j.stems = None  # 유지되는 RUNNING의 스템은 건드리지 않는다
        self._jobs = keep
        self.jobs_reset.emit()

    def _row_of(self, job: Job) -> int:
        """제거로 목록에서 사라진 작업은 -1(emit 생략용)."""
        try:
            return self._jobs.index(job)
        except ValueError:
            return -1

    def start(self) -> None:
        # 워커를 항상 투입한다(풀 maxThreadCount=1 → 직렬화). 실행 중 추가된
        # QUEUED 작업도 다음 패스에서 처리되므로 조용히 유실되지 않는다.
        self._pool.start(_Worker(self))

    def set_device(self, device: Device) -> None:
        """실행 디바이스를 런타임에 교체한다(FR-01-2 수동 백엔드 선택 반영)."""
        self._device = device

    # ── 워커 스레드에서만 호출 ────────────────────────────────────────────────
    def _run_pending(self) -> None:
        try:
            self._run_pending_jobs()
        except RuntimeError:
            pass  # 창/큐가 닫힌 뒤 남은 워커의 emit — 조용히 포기(정리 경합)

    def _run_pending_jobs(self) -> None:
        device = self._device or (detect_devices() or [Device("cpu", -1, "CPU")])[0]
        while True:
            pending = [j for j in list(self._jobs) if j.status == JobStatus.QUEUED]
            if not pending:
                return
            for job in pending:
                if job not in self._jobs:
                    continue  # 처리 대기 중 제거됨 — 안전히 건너뜀
                last_emit = [0.0]

                def on_update(job=job) -> None:
                    now = time.monotonic()
                    if now - last_emit[0] >= self.progress_interval_s:
                        last_emit[0] = now
                        row = self._row_of(job); (self.job_updated.emit(row) if row >= 0 else None)

                if job.stems and job.transcribe_formats:
                    # 스템이 남아 있으면 전사 전용 재실행 — 재분리(수 분) 생략
                    process_transcribe_job(job, cancel=lambda j=job: j.cancelled,
                                           engine_fn=self._transcribe_engine,
                                           on_update=on_update)
                else:
                    process_job(job, device, cancel=lambda j=job: j.cancelled,
                                infer=self._infer, on_update=on_update)
                    if job.status == JobStatus.DONE and job.transcribe_formats:
                        process_transcribe_job(job, cancel=lambda j=job: j.cancelled,
                                               engine_fn=self._transcribe_engine,
                                               on_update=on_update)
                row = self._row_of(job); (self.job_updated.emit(row) if row >= 0 else None)
                if job.status == JobStatus.DONE:
                    # 메모리 상한: 최근 완료 1개만 스템을 유지한다(곡당 수백 MB).
                    for other in self._jobs:
                        if other is not job and other.stems is not None:
                            other.stems = None
                            other_row = self._row_of(other)
                            if other_row >= 0:
                                self.job_updated.emit(other_row)
                for msg in job.notices:
                    self.notice.emit(msg)  # FR-01-3 폴백 토스트
                if job.reprocessed and job.status == JobStatus.DONE:
                    self.notice.emit(f"{job.source.name}: 출력 이상 감지 → CPU로 재처리 완료")
                elif job.status == JobStatus.FAILED:
                    self.notice.emit(f"{job.source.name}: 처리 실패 — {job.error}")
