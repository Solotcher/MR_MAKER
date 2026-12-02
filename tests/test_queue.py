"""pipeline 계약 테스트 (FR-02-3 대기열, NFR-02 자동 재처리, FR-05-2 파일명)."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from studiostem.audio.io import AudioBuffer
from studiostem.pipeline.job import Job, JobStatus
from studiostem.pipeline.queue import BatchQueue, process_job
from studiostem.separation.engine import STEMS_6, Device

SR = 44100
CPU = Device("cpu", -1, "CPU")
DML = Device("dml", 0, "AMD (DirectML)")


def _good_stems(n: int = 4410, amp: float = 0.3) -> dict[str, AudioBuffer]:
    t = np.arange(n) / SR
    x = amp * np.sin(2 * np.pi * 220 * t)
    buf = AudioBuffer(np.stack([x, x]).astype(np.float32), SR)
    return {k: buf for k in STEMS_6}


def _silent_stems(n: int = 4410) -> dict[str, AudioBuffer]:
    z = AudioBuffer(np.zeros((2, n), np.float32), SR)
    return {k: z for k in STEMS_6}


def _job(tmp_path: Path, name: str = "song", mode: str = "6stem",
         formats: tuple[str, ...] = ("wav",)) -> Job:
    src = tmp_path / "in" / f"{name}.wav"
    src.parent.mkdir(parents=True, exist_ok=True)
    import wave
    t = np.arange(SR) / SR
    x = (0.3 * np.sin(2 * np.pi * 220 * t) * 32767).astype("<i2")
    with wave.open(str(src), "wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(SR)
        wf.writeframes(np.stack([x, x]).T.tobytes())
    return Job(source=src, mode=mode, exclude={"vocals"},
               output_dir=tmp_path / "out", formats=formats)


# ── process_job ───────────────────────────────────────────────────────────────

def test_process_job_success(tmp_path: Path) -> None:
    job = _job(tmp_path, formats=("wav", "mp3"))
    process_job(job, CPU, cancel=lambda: False,
                infer=lambda buf, mode, device: _good_stems(buf.samples.shape[1]))
    assert job.status == JobStatus.DONE
    names = [p.name for p in job.outputs]
    assert "song_MR.wav" in names and "song_MR.mp3" in names
    assert "song_drums.wav" in names and "song_vocals.wav" in names, \
        "6-Stem 모드는 개별 스템도 WAV로 내보낸다(FR-05-2 {원본}_{트랙})"
    assert all(p.exists() for p in job.outputs)


def test_process_job_silence_reprocess(tmp_path: Path) -> None:
    calls: list[str] = []

    def fake(buf, mode, device):
        calls.append(device.backend)
        return _silent_stems() if device.backend == "dml" else _good_stems()

    job = _job(tmp_path)
    process_job(job, DML, cancel=lambda: False, infer=fake)
    assert calls == ["dml", "cpu"], "무음 출력 → CPU 1회 재실행(NFR-02)"
    assert job.reprocessed
    assert job.status == JobStatus.DONE
    assert max(float(np.abs(s.samples).max()) for s in job.stems.values()) > 0, \
        "재처리 후 job.stems도 CPU 결과로 교체(전사 무음 오염 방지)"


def test_process_job_silence_on_cpu_fails(tmp_path: Path) -> None:
    job = _job(tmp_path)
    process_job(job, CPU, cancel=lambda: False,
                infer=lambda buf, mode, device: _silent_stems())
    assert job.status == JobStatus.FAILED
    assert job.error is not None


def test_process_job_clipping_reprocess(tmp_path: Path) -> None:
    calls: list[str] = []

    def fake(buf, mode, device):
        calls.append(device.backend)
        if device.backend == "dml":
            bad = AudioBuffer(np.full((2, 4410), 1.0, np.float32), SR)
            return {k: bad for k in STEMS_6}  # 전부 포화 → 클리핑
        return _good_stems(amp=0.1)  # 노멀라이즈 off여도 합 피크 0.5로 무클리핑

    job = _job(tmp_path)
    job.normalize = False  # 정규화가 클리핑을 지워버리므로 off 시나리오로 검증
    process_job(job, DML, cancel=lambda: False, infer=fake)
    assert calls == ["dml", "cpu"]
    assert job.reprocessed and job.status == JobStatus.DONE


def test_cancel_mid_run(tmp_path: Path) -> None:
    job = _job(tmp_path)
    state = {"cancelled": False}

    def cancel():
        return state["cancelled"]

    def fake(buf, mode, device):
        state["cancelled"] = True  # 분리 중 취소 요청 시뮬레이션
        return _good_stems()

    process_job(job, CPU, cancel=cancel, infer=fake)
    assert job.status == JobStatus.CANCELLED
    assert job.outputs == (), "취소 시 출력 없음"


# ── BatchQueue ────────────────────────────────────────────────────────────────

def test_failed_job_does_not_stop_queue(tmp_path: Path, qtbot) -> None:
    def fail_first(buf, mode, device):
        if not hasattr(fail_first, "called"):
            fail_first.called = True
            raise RuntimeError("고장난 입력")
        return _good_stems(buf.samples.shape[1])

    q = BatchQueue(device=CPU, infer=fail_first)
    q.add(_job(tmp_path, "bad"))
    q.add(_job(tmp_path, "good"))
    q.start()
    qtbot.waitUntil(lambda: all(j.status in (JobStatus.DONE, JobStatus.FAILED)
                                for j in q.jobs), timeout=10000)
    assert q.jobs[0].status == JobStatus.FAILED
    assert q.jobs[1].status == JobStatus.DONE, "실패 작업이 대기열을 중단시키지 않음"


def test_batchqueue_move_priority(tmp_path: Path, qtbot) -> None:
    order: list[str] = []

    def fake(buf, mode, device):
        order.append(buf.samples.shape)
        return _good_stems(buf.samples.shape[1])

    q = BatchQueue(device=CPU, infer=fake)
    for name in ("first", "second", "third"):
        q.add(_job(tmp_path, name))
    q.move(2, -1)
    assert [j.source.stem for j in q.jobs] == ["first", "third", "second"]
    q.start()
    qtbot.waitUntil(lambda: all(j.status == JobStatus.DONE for j in q.jobs),
                    timeout=10000)
    assert len(order) == 3


def test_batchqueue_retry(tmp_path: Path, qtbot) -> None:
    q = BatchQueue(device=CPU, infer=lambda buf, mode, device: _good_stems())
    q.add(_job(tmp_path, "r"))
    q.jobs[0].status = JobStatus.FAILED
    q.retry(0)
    assert q.jobs[0].status == JobStatus.QUEUED
    qtbot.waitUntil(lambda: q.jobs[0].status == JobStatus.DONE, timeout=10000)


def test_queue_processes_job_added_while_running(tmp_path: Path, qtbot) -> None:
    """실행 중 대기열에 추가된 작업도 다음 패스에서 처리된다(스냅샷 유실 방지)."""
    def fake(buf, mode, device):
        if not getattr(fake, "added", False):
            fake.added = True
            q.add(_job(tmp_path, "late"))  # 첫 작업 처리 중 추가
        return _good_stems(buf.samples.shape[1])

    q = BatchQueue(device=CPU, infer=fake)
    q.add(_job(tmp_path, "first"))
    q.start()
    qtbot.waitUntil(lambda: len(q.jobs) == 2 and
                    all(j.status == JobStatus.DONE for j in q.jobs), timeout=10000)


def test_batchqueue_notice_on_reprocess(tmp_path: Path, qtbot) -> None:
    calls: list[str] = []

    def fake(buf, mode, device):
        calls.append(device.backend)
        return _silent_stems() if device.backend == "dml" else _good_stems()

    q = BatchQueue(device=DML, infer=fake)
    q.add(_job(tmp_path, "n"))
    with qtbot.waitSignal(q.notice, timeout=10000):
        q.start()
    qtbot.waitUntil(lambda: q.jobs[0].status == JobStatus.DONE, timeout=10000)
    assert q.jobs[0].reprocessed


def test_fallback_notice_flows_to_queue(tmp_path: Path, qtbot, monkeypatch) -> None:
    """FR-01-3: 엔진 폴백 알림이 job.notices를 거쳐 notice 시그널로 흐른다."""
    import studiostem.pipeline.queue as qmod

    def fake_sep(buf, mode, device, on_progress=None, on_notice=None):
        if on_notice:
            on_notice("DirectML 처리 실패 — CPU로 전환합니다")
        return _good_stems(buf.samples.shape[1])

    monkeypatch.setattr(qmod, "separate", fake_sep)
    q = BatchQueue(device=DML, infer=None)  # None → _default_separate 경로
    q.add(_job(tmp_path, "fb"))
    with qtbot.waitSignal(q.notice, timeout=10000) as blocker:
        q.start()
    qtbot.waitUntil(lambda: q.jobs[0].status == JobStatus.DONE, timeout=10000)
    assert any("CPU" in n for n in q.jobs[0].notices)
    assert "CPU" in str(blocker.args)


def test_progress_updates_emit(tmp_path: Path, qtbot, monkeypatch) -> None:
    """PRD §6-2: 처리 중 진행률이 UI에 실시간 반영된다(job_updated 다발)."""
    import studiostem.pipeline.queue as qmod

    def fake_sep(buf, mode, device, on_progress=None, on_notice=None):
        if on_progress:
            on_progress(0.5)
        return _good_stems(buf.samples.shape[1])

    monkeypatch.setattr(qmod, "separate", fake_sep)
    q = BatchQueue(device=CPU, infer=None)
    q.progress_interval_s = 0.0  # 테스트: 스로틀 없이 즉시 발신
    received: list[int] = []
    q.job_updated.connect(lambda r: received.append(r))
    q.add(_job(tmp_path, "pg"))
    q.start()
    # 상태 DONE은 워커 스레드에서 먼저 보이므로, queued emit 전달 완료(결과)를 기다린다
    qtbot.waitUntil(lambda: received.count(0) >= 2, timeout=10000)
    assert received.count(0) >= 2, "진행 중 업데이트 발신"
    assert q.jobs[0].progress == 1.0

def test_old_jobs_release_stems(tmp_path: Path, qtbot) -> None:
    """완료 작업이 늘어도 스템은 최근 1개만 유지 — 메모리(곡당 수백 MB) 상한."""
    q = BatchQueue(device=CPU, infer=lambda buf, mode, device: _good_stems())
    q.add(_job(tmp_path, "old"))
    q.add(_job(tmp_path, "new"))
    q.start()
    qtbot.waitUntil(lambda: all(j.status == JobStatus.DONE for j in q.jobs),
                    timeout=10000)
    assert q.jobs[0].stems is None, "구작업 스템 해제"
    assert q.jobs[1].stems is not None, "최근 작업 스템 유지([MIDI 추출] 대상)"

# ── 보컬 잔류 비율: 파일명 접미 (Task 1) ──────────────────────────────────────

def test_job_vocal_ratio_names_output(tmp_path: Path) -> None:
    job = _job(tmp_path)
    job.vocal_ratio = 0.2
    process_job(job, CPU, cancel=lambda: False,
                infer=lambda buf, mode, device: _good_stems(buf.samples.shape[1]))
    assert "song_MR_v20.wav" in [p.name for p in job.outputs]


def test_job_default_ratio_keeps_name(tmp_path: Path) -> None:
    job = _job(tmp_path)
    process_job(job, CPU, cancel=lambda: False,
                infer=lambda buf, mode, device: _good_stems(buf.samples.shape[1]))
    assert "song_MR.wav" in [p.name for p in job.outputs]

# ── 대기열 제거 (2026-11-28-queue-remove Task 1) ──────────────────────────────

def test_remove_queued_job(tmp_path: Path, qtbot) -> None:
    q = BatchQueue(device=CPU)
    q.add(_job(tmp_path, "a"))
    q.add(_job(tmp_path, "b"))
    resets = []
    q.jobs_reset.connect(lambda: resets.append(1))
    q.remove(0)
    assert [j.source.stem for j in q.jobs] == ["b"]
    assert resets, "jobs_reset 발신(빈 상태 안내 갱신 포함)"


def test_remove_releases_stems_and_refuses_running(tmp_path: Path) -> None:
    q = BatchQueue(device=CPU)
    q.add(_job(tmp_path, "a"))
    q.jobs[0].stems = _good_stems()
    q.jobs[0].status = JobStatus.RUNNING
    q.remove(0)
    assert len(q.jobs) == 1, "RUNNING은 제거 거부"
    q.jobs[0].status = JobStatus.DONE
    q.remove(0)
    assert q.jobs == [] and q.jobs[0:0] == []


def test_clear_removes_all_but_running(tmp_path: Path) -> None:
    q = BatchQueue(device=CPU)
    for n in ("a", "b", "c"):
        q.add(_job(tmp_path, n))
    q.jobs[1].status = JobStatus.RUNNING
    q.clear()
    assert [j.source.stem for j in q.jobs] == ["b"], "RUNNING만 남음"


def test_worker_survives_removal_of_pending_job(tmp_path: Path, qtbot) -> None:
    """처리 중 다른 대기 행이 제거돼도 워커는 남은 작업을 끝까지 처리한다."""
    q = BatchQueue(device=CPU)

    def fake(buf, mode, device):
        for i, j in enumerate(list(q.jobs)):
            if j.source.stem == "late" and j.status == JobStatus.QUEUED:
                q.remove(i)
        return _good_stems(buf.samples.shape[1])

    q._infer = fake
    q.add(_job(tmp_path, "first"))
    q.add(_job(tmp_path, "late"))
    q.start()
    qtbot.waitUntil(lambda: len(q.jobs) == 1 and
                    q.jobs[0].status == JobStatus.DONE, timeout=10000)
    assert q.jobs[0].source.stem == "first", "남은 작업은 끝까지 처리"

# ── 제거 리뷰 수정 (C-1 범위 가드, I-1 clear 스템 보존) ────────────────────────

def test_remove_invalid_row_is_noop(tmp_path: Path) -> None:
    """무선택 Delete(row=-1)로 최신 작업이 삭제되면 안 된다(리뷰 C-1)."""
    q = BatchQueue(device=CPU)
    q.add(_job(tmp_path, "only"))
    q.remove(-1)
    q.remove(5)
    assert len(q.jobs) == 1, "범위 밖 제거는 무시"


def test_clear_keeps_running_stems(tmp_path: Path) -> None:
    """clear 후 유지되는 RUNNING 작업의 스템은 보존된다(리뷰 I-1 — 전사 전환 방지)."""
    q = BatchQueue(device=CPU)
    q.add(_job(tmp_path, "run"))
    job = q.jobs[0]
    job.status = JobStatus.RUNNING
    job.stems = _good_stems()
    job.transcribe_formats = ("midi",)
    q.clear()
    assert q.jobs == [job]
    assert job.stems is not None, "유지 작업의 스템 보존 — 전사 DONE 유지"


def test_row_of_unknown_job_is_minus_one(tmp_path: Path) -> None:
    """목록에 없는 작업 행 조회는 -1(emit 억제 계약 — 리뷰 I-2 가드 핀)."""
    q = BatchQueue(device=CPU)
    assert q._row_of(_job(tmp_path, "x")) == -1

# ── 작업 단계 표시 (2026-11-28-job-stage-status Task 1) ───────────────────────

def test_job_stage_transitions(tmp_path: Path, qtbot) -> None:
    q = BatchQueue(device=CPU)
    seen: list[str] = []

    def fake(buf, mode, device):
        seen.append(q.jobs[0].stage)
        return _good_stems(buf.samples.shape[1])

    q._infer = fake
    job = _job(tmp_path, "s")
    job.transcribe_formats = ("midi",)
    q.add(job)

    def fake_tr(stems, quantize, **kw):
        seen.append(job.stage)
        from studiostem.transcribe.engine import TranscriptionResult
        return TranscriptionResult(stems={}, bpm=120.0,
                                   beats=np.array([0.0]),
                                   downbeats=np.array([0.0]))

    q._transcribe_engine = fake_tr
    q.start()
    qtbot.waitUntil(lambda: job.status == JobStatus.DONE, timeout=10000)
    assert "분리" in seen and "전사" in seen, "단계 기록"
