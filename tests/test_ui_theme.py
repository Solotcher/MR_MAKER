"""UI 테마/디자인 개선 계약 테스트 (언슬롭 2026-11-28 — 승인 항목 1~7)."""
from __future__ import annotations

from studiostem.pipeline.queue import BatchQueue
from studiostem.separation.engine import Device
from studiostem.ui.export_bar import ExportBar
from studiostem.ui.main_window import MainWindow
from studiostem.ui.queue_panel import QueuePanel
from studiostem.ui.workspace import Workspace

CPU = Device("cpu", -1, "CPU")


def test_badge_uses_status_dot_not_emoji(qtbot) -> None:
    win = MainWindow(device=CPU)
    qtbot.addWidget(win)
    text = win.device_badge.text()
    assert "●" in text, "이모지 대신 상태 도트"
    assert "CPU" in text, "장치 라벨 유지"
    assert not any(ch in text for ch in ("🟢", "🟡", "⚪")), "이모지 제거"


def test_tab_label_shortened(qtbot) -> None:
    ws = Workspace()
    qtbot.addWidget(ws)
    assert ws.tabText(2) == "MIDI 추출", "탭명은 짧게"


def test_export_bar_has_primary_action(qtbot) -> None:
    bar = ExportBar()
    qtbot.addWidget(bar)
    from PySide6.QtWidgets import QPushButton
    primaries = [b for b in bar.findChildren(QPushButton) if b.objectName() == "primary"]
    assert primaries and primaries[0].text() == "변환 시작", "주 액션 단 하나"


def test_empty_state_hint_toggles(qtbot) -> None:
    q = BatchQueue(device=CPU)
    panel = QueuePanel(q)
    qtbot.addWidget(panel)
    panel.show()
    assert panel._empty_hint.isVisible(), "빈 큐에는 안내 문구"
    from studiostem.audio.io import AudioBuffer
    import numpy as np
    from studiostem.pipeline.job import Job
    job = Job(source=__import__("pathlib").Path("x.wav"), mode="2stem",
              exclude=set(), output_dir=__import__("pathlib").Path("."),
              formats=("wav",))
    q.add(job)
    assert not panel._empty_hint.isVisible(), "작업이 있으면 안내 숨김"


def test_queue_rows_use_progress_delegate(qtbot) -> None:
    from studiostem.ui.queue_panel import ProgressDelegate
    panel = QueuePanel(BatchQueue(device=CPU))
    qtbot.addWidget(panel)
    assert isinstance(panel._list.itemDelegate(), ProgressDelegate)


def test_theme_applies(qtbot) -> None:
    from PySide6.QtWidgets import QApplication
    from studiostem.ui.theme import apply_theme
    app = QApplication.instance()
    apply_theme(app)
    assert "#primary" in app.styleSheet(), "주 액션 스타일 포함"
