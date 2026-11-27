"""Phase 2 탭 UI 계약 테스트 (FR-04, Task 6)."""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np
from pretty_midi import Instrument, Note, PrettyMIDI

from studiostem.audio.io import AudioBuffer
from studiostem.pipeline.job import JobStatus
from studiostem.separation.engine import STEMS_6, Device
from studiostem.ui.main_window import MainWindow
from studiostem.ui.workspace import Workspace

SR = 44100
CPU = Device("cpu", -1, "CPU")


def _make_src(path: Path, dur: float = 1.0) -> None:
    t = np.arange(int(SR * dur)) / SR
    x = (0.2 * np.sin(2 * np.pi * 220 * t) * 32767).astype("<i2")
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(SR)
        wf.writeframes(np.stack([x, x]).T.tobytes())


def _good_separation(buf, mode, device):
    n = buf.samples.shape[1]
    t = np.arange(n) / SR
    x = (0.1 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    one = AudioBuffer(np.stack([x, x]), SR)
    return {k: one for k in STEMS_6}


def _fake_transcribe(stems, quantize, **kw):
    pm = PrettyMIDI(initial_tempo=120)
    inst = Instrument(program=53, name="vocals")
    inst.notes.append(Note(velocity=100, pitch=72, start=0.0, end=0.4))
    pm.instruments.append(inst)
    from studiostem.transcribe.engine import TranscriptionResult
    return TranscriptionResult(stems={"vocals": pm}, bpm=120.0,
                               beats=np.array([0.0, 0.5]), downbeats=np.array([0.0]))


def test_phase2_tab_enabled(qtbot) -> None:
    ws = Workspace()
    qtbot.addWidget(ws)
    assert ws.isTabEnabled(2), "Phase 2 탭 활성화"
    assert ws.quantize() == "none"
    ws._quantize_combo.setCurrentIndex(1)  # 1/8박
    assert ws.quantize() == "8th"


def test_run_transcription_produces_midi(qtbot, tmp_path: Path) -> None:
    src = tmp_path / "song.wav"
    _make_src(src)
    win = MainWindow(device=CPU, infer=_good_separation, transcribe_engine=_fake_transcribe)
    qtbot.addWidget(win)
    win.export_bar.set_output_dir(tmp_path / "out")
    win.add_files([src])
    win.export_bar.start_clicked.emit()
    qtbot.waitUntil(lambda: win.queue.jobs and
                    win.queue.jobs[0].status == JobStatus.DONE, timeout=20000)
    win.run_transcription()
    qtbot.waitUntil(lambda: any(p.name.endswith("_MIDI.mid")
                                for p in win.queue.jobs[0].outputs), timeout=20000)
    assert win.queue.jobs[0].status == JobStatus.DONE


def test_run_transcription_without_done_job_shows_hint(qtbot) -> None:
    win = MainWindow(device=CPU, infer=_good_separation, transcribe_engine=_fake_transcribe)
    qtbot.addWidget(win)
    win.run_transcription()
    assert "분리" in win.statusBar().currentMessage(), "완료된 분리가 없으면 안내 표시"
