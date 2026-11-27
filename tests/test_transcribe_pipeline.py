"""파이프라인 전사 단계 계약 테스트 (FR-04, Task 5)."""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np
import pytest
from pretty_midi import Instrument, Note, PrettyMIDI

from studiostem.audio.io import AudioBuffer
from studiostem.pipeline.job import Job, JobStatus
from studiostem.pipeline.queue import BatchQueue, process_transcribe_job
from studiostem.separation.engine import STEMS_6, Device

SR = 44100
CPU = Device("cpu", -1, "CPU")


def _make_src(path: Path) -> None:
    t = np.arange(SR) / SR
    x = (0.2 * np.sin(2 * np.pi * 220 * t) * 32767).astype("<i2")
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(SR)
        wf.writeframes(np.stack([x, x]).T.tobytes())


def _result():
    pm = PrettyMIDI(initial_tempo=120)
    inst = Instrument(program=53, name="vocals")
    inst.notes.append(Note(velocity=100, pitch=72, start=0.0, end=0.4))
    pm.instruments.append(inst)
    from studiostem.transcribe.engine import TranscriptionResult
    return TranscriptionResult(stems={"vocals": pm}, bpm=120.0,
                               beats=np.array([0.0, 0.5]),
                               downbeats=np.array([0.0]))


def _job_with_stems(tmp_path: Path, transcribe_formats=("midi", "musicxml")) -> Job:
    src = tmp_path / "song.wav"
    _make_src(src)
    stems = {k: AudioBuffer(np.zeros((2, 1000), np.float32), SR) for k in ("vocals",)}
    job = Job(source=src, mode="6stem", exclude={"vocals"},
              output_dir=tmp_path / "out", formats=("wav",),
              transcribe_formats=transcribe_formats, stems=stems)
    return job


def test_transcribe_job_success(tmp_path: Path) -> None:
    job = _job_with_stems(tmp_path)
    job.status = JobStatus.DONE
    process_transcribe_job(job, cancel=lambda: False, engine_fn=lambda s, q, **kw: _result())
    assert job.status == JobStatus.DONE
    names = {p.name for p in job.outputs}
    assert "song_MIDI.mid" in names
    assert "song_vocals.mid" in names
    assert "song_score.musicxml" in names
    assert all(p.exists() for p in job.outputs)


def test_transcribe_job_cancel(tmp_path: Path) -> None:
    job = _job_with_stems(tmp_path)
    job.status = JobStatus.DONE
    state = {"flag": False}
    seen: list[JobStatus] = []

    def fake(stems, quantize, **kw):
        seen.append(job.status)  # 전사 중에는 RUNNING이어야 취소가 유효
        state["flag"] = True
        return _result()

    process_transcribe_job(job, cancel=lambda: state["flag"], engine_fn=fake)
    assert seen == [JobStatus.RUNNING]
    assert job.status == JobStatus.CANCELLED
    assert not any(p.name.endswith((".mid", ".musicxml")) for p in job.outputs)


def test_transcribe_outputs_deduped_on_rerun(tmp_path: Path) -> None:
    job = _job_with_stems(tmp_path)
    job.status = JobStatus.DONE
    for _ in range(2):
        process_transcribe_job(job, cancel=lambda: False,
                               engine_fn=lambda s, q, **kw: _result())
    names = [p.name for p in job.outputs]
    assert len(names) == len(set(names)), "반복 전사 시 outputs 중복 없음"


def test_transcribe_engine_error_fails_job(tmp_path: Path) -> None:
    job = _job_with_stems(tmp_path)
    job.status = JobStatus.DONE

    def boom(stems, quantize, **kw):
        raise RuntimeError("모델 로드 실패")

    process_transcribe_job(job, cancel=lambda: False, engine_fn=boom)
    assert job.status == JobStatus.FAILED
    assert job.error is not None


def test_queue_auto_transcribes_after_separation(tmp_path: Path, qtbot) -> None:
    _make_src(tmp_path / "auto.wav")

    def fake_separation(buf, mode, device):
        # NFR-02 무음 재처리를 피하기 위해 소리 있는 스템 반환
        t = np.arange(1000) / SR
        x = (0.1 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
        one = AudioBuffer(np.stack([x, x]), SR)
        return {k: one for k in STEMS_6}

    def fake_transcribe(stems, quantize, **kw):
        return _result()

    q = BatchQueue(device=CPU, infer=fake_separation, transcribe_engine=fake_transcribe)
    job = _job_with_stems(tmp_path, transcribe_formats=("midi",))
    job.source = tmp_path / "auto.wav"
    job.stems = None
    q.add(job)
    q.start()
    qtbot.waitUntil(lambda: any(p.name.endswith("_MIDI.mid") for p in job.outputs),
                    timeout=20000)
    names = {p.name for p in job.outputs}
    assert "auto_MIDI.mid" in names, "분리 DONE 후 전사가 자동 실행됨"
    assert job.outputs
