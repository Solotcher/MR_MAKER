"""NFR-03 임시파일 정리 검증: 작업 완료/취소 후 임시 잔여물이 없어야 한다.

현재 설계는 decode/분리가 전부 파이프·TemporaryDirectory 기반이라 작업 수준
임시파일이 존재하지 않는다(Task 5 Ruling). 이 테스트는 잔여물 부재를 구조적으로
보증하는 회귀 가드다.
"""
from __future__ import annotations

import os
import tempfile
import wave
from pathlib import Path

import numpy as np

from studiostem.audio.io import AudioBuffer
from studiostem.pipeline.job import Job, JobStatus
from studiostem.pipeline.queue import process_job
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


def _make_job(tmp_path: Path, name: str = "clean") -> Job:
    src = tmp_path / f"{name}.wav"
    _make_src(src)
    return Job(source=src, mode="6stem", exclude={"vocals"},
               output_dir=tmp_path / "out", formats=("wav",))


def _stems() -> dict[str, AudioBuffer]:
    t = np.arange(4410) / SR
    x = (0.1 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
    buf = AudioBuffer(np.stack([x, x]), SR)
    return {k: buf for k in STEMS_6}


def _residue() -> list[Path]:
    temp = Path(os.environ.get("TEMP", tempfile.gettempdir()))
    return list(temp.glob("studiostem*"))


def test_temp_dir_removed_after_job(tmp_path: Path) -> None:
    job = _make_job(tmp_path)
    process_job(job, CPU, cancel=lambda: False, infer=lambda b, m, d: _stems())
    assert job.status == JobStatus.DONE
    assert _residue() == [], "작업 완료 후 %TEMP%에 잔여물 없음(NFR-03)"


def test_temp_dir_removed_after_cancel(tmp_path: Path) -> None:
    job = _make_job(tmp_path, "cancel")
    state = {"flag": False}

    def fake(buf, mode, device):
        state["flag"] = True
        return _stems()

    process_job(job, CPU, cancel=lambda: state["flag"], infer=fake)
    assert job.status == JobStatus.CANCELLED
    assert _residue() == [], "취소 후에도 %TEMP%에 잔여물 없음(NFR-03)"


def test_no_temp_after_real_separation(tmp_path: Path) -> None:
    """기본 분리기(demucs-onnx TemporaryDirectory)도 CPU 소형 입력에서 잔여물 없음."""
    job = _make_job(tmp_path, "real")
    t = np.arange(SR) / SR
    x = (0.2 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    # 5초 합성 입력 → CPU로 실제 분리(모델 캐시 존재 시 네트워크 없음)
    _make_src(job.source)
    import wave as _w
    five = np.zeros((2, SR * 5), np.float32)
    five[:, : SR] = np.stack([x, x])
    job.source = tmp_path / "real5.wav"
    with _w.open(str(job.source), "wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(SR)
        pcm = (five.T * 32767).astype("<i2")
        wf.writeframes(pcm.tobytes())
    process_job(job, CPU, cancel=lambda: False, infer=None)
    assert _residue() == [], "실분리 후 %TEMP%에 잔여물 없음(NFR-03)"
