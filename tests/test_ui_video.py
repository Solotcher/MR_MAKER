"""영상 입력/음원 추출 UI 계약 테스트 (2026-11-28-video-audio-extract Task 3)."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QFileDialog

from studiostem.pipeline.queue import BatchQueue
from studiostem.separation.engine import Device
from studiostem.ui.export_bar import ExportBar
from studiostem.ui.main_window import MainWindow
from studiostem.ui.queue_panel import QueuePanel
from tests.test_io import _make_mp4

CPU = Device("cpu", -1, "CPU")


def test_extract_button_exists_and_signal(qtbot) -> None:
    bar = ExportBar()
    qtbot.addWidget(bar)
    assert hasattr(bar, "extract_audio_clicked"), "[영상 음원 추출] 버튼 신호"
    with qtbot.waitSignal(bar.extract_audio_clicked, timeout=1000):
        bar._extract_btn.click()


def test_extract_audio_from_dialog(qtbot, tmp_path: Path, monkeypatch) -> None:
    mp4 = tmp_path / "clip.mp4"
    _make_mp4(mp4)
    win = MainWindow(device=CPU)
    qtbot.addWidget(win)
    win.export_bar.set_output_dir(tmp_path / "out")
    monkeypatch.setattr(QFileDialog, "getOpenFileNames",
                        staticmethod(lambda *a, **k: ([str(mp4)], "")))
    win._extract_audio()
    assert (tmp_path / "out" / "clip.mp3").exists()
    assert "음원 추출" in win.statusBar().currentMessage()


def test_extract_audio_failure_notice(qtbot, tmp_path: Path, monkeypatch) -> None:
    fake = tmp_path / "x.mp4"
    fake.write_bytes(b"not a video")
    win = MainWindow(device=CPU)
    qtbot.addWidget(win)
    win.export_bar.set_output_dir(tmp_path / "out2")
    monkeypatch.setattr(QFileDialog, "getOpenFileNames",
                        staticmethod(lambda *a, **k: ([str(fake)], "")))
    win._extract_audio()
    assert "실패" in win.statusBar().currentMessage() or "0건" in win.statusBar().currentMessage()


def test_queue_dialog_filter_includes_video(qtbot, monkeypatch) -> None:
    captured: dict = {}

    def fake_dialog(*a, **k):
        captured["filter"] = a[3] if len(a) > 3 else k.get("filter", "")
        return ([], "")

    monkeypatch.setattr(QFileDialog, "getOpenFileNames", fake_dialog)
    panel = QueuePanel(BatchQueue(device=CPU))
    qtbot.addWidget(panel)
    panel._pick_files()
    assert ".mp4" in captured.get("filter", ""), "파일 대화상자 필터에 영상 포함"
