"""영상 입력/음원 추출 UI 계약 테스트 (2026-11-28-video-audio-extract Task 3 + 최종 리뷰 수정)."""
from __future__ import annotations

import threading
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
    # 백그라운드 실행 — 완료 메시지("완료")로 완료 판정 (GUI 블로킹 금지)
    qtbot.waitUntil(lambda: "완료" in win.statusBar().currentMessage(), timeout=10000)
    assert (tmp_path / "out" / "clip.mp3").exists()
    assert "음원 추출" in win.statusBar().currentMessage()
    assert win.export_bar._extract_btn.isEnabled(), "완료 후 버튼 복구"


def test_extract_button_disabled_while_running(qtbot, tmp_path: Path, monkeypatch) -> None:
    mp4 = tmp_path / "clip.mp4"
    _make_mp4(mp4)
    win = MainWindow(device=CPU)
    qtbot.addWidget(win)
    win.export_bar.set_output_dir(tmp_path / "out")
    release = threading.Event()
    calls: list[Path] = []
    import studiostem.audio.io as audio_io
    real_extract = audio_io.extract_audio  # 몽키패치 전에 캡처(재귀 방지)

    def slow_extract(video, out, mp3_kbps=320):
        calls.append(Path(video))
        release.wait(5)
        return real_extract(video, out, mp3_kbps)

    monkeypatch.setattr("studiostem.audio.io.extract_audio", slow_extract)
    monkeypatch.setattr(QFileDialog, "getOpenFileNames",
                        staticmethod(lambda *a, **k: ([str(mp4)], "")))
    win._extract_audio()
    qtbot.waitUntil(lambda: bool(calls), timeout=5000), "워커 시작"
    assert not win.export_bar._extract_btn.isEnabled(), "실행 중 버튼 비활성(GUI 블로킹 방지)"
    release.set()
    qtbot.waitUntil(lambda: win.export_bar._extract_btn.isEnabled(), timeout=5000)
    assert (tmp_path / "out" / "clip.mp3").exists()


def test_extract_audio_failure_notice(qtbot, tmp_path: Path, monkeypatch) -> None:
    fake = tmp_path / "x.mp4"
    fake.write_bytes(b"not a video")
    win = MainWindow(device=CPU)
    qtbot.addWidget(win)
    win.export_bar.set_output_dir(tmp_path / "out2")
    monkeypatch.setattr(QFileDialog, "getOpenFileNames",
                        staticmethod(lambda *a, **k: ([str(fake)], "")))
    win._extract_audio()
    qtbot.waitUntil(lambda: "완료" in win.statusBar().currentMessage(), timeout=10000)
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

def test_extract_failure_shows_reason(qtbot, tmp_path: Path, monkeypatch) -> None:
    """실패 원인(파일명·사유)이 상태바에 보인다 — '0건'만으로는 원인을 알 수 없다."""
    fake = tmp_path / "x.mp4"
    fake.write_bytes(b"not a video")
    win = MainWindow(device=CPU)
    qtbot.addWidget(win)
    win.export_bar.set_output_dir(tmp_path / "out3")
    monkeypatch.setattr(QFileDialog, "getOpenFileNames",
                        staticmethod(lambda *a, **k: ([str(fake)], "")))
    win._extract_audio()
    qtbot.waitUntil(lambda: "완료" in win.statusBar().currentMessage(), timeout=10000)
    msg = win.statusBar().currentMessage()
    assert "x.mp4" in msg, "실패 파일명 표시"


def test_queue_dialog_filter_label_is_media(qtbot, monkeypatch) -> None:
    captured: dict = {}

    def fake_dialog(*a, **k):
        captured["filter"] = a[3] if len(a) > 3 else k.get("filter", "")
        return ([], "")

    monkeypatch.setattr(QFileDialog, "getOpenFileNames", fake_dialog)
    panel = QueuePanel(BatchQueue(device=CPU))
    qtbot.addWidget(panel)
    panel._pick_files()
    assert captured.get("filter", "").startswith("미디어"), "라벨-내용 일치(오디오+영상)"

