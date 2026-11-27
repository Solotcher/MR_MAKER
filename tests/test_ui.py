"""UI 프레임 스모크 테스트 (FR-01-1/2, FR-02-1/3, FR-03-1, FR-05-2)."""
from __future__ import annotations

from pathlib import Path

import pytest

from studiostem.separation.engine import Device
from studiostem.ui.export_bar import ExportBar
from studiostem.ui.main_window import MainWindow, SettingsDialog
from studiostem.ui.workspace import Workspace

CPU = Device("cpu", -1, "CPU")


def _fake(buf, mode, device):  # 실행되지 않음(이 테스트群에서 start 안 함)
    raise AssertionError("테스트에서 분리기가 호출되면 안 됨")


def test_main_window_launches(qtbot) -> None:
    win = MainWindow(device=CPU, infer=_fake)
    qtbot.addWidget(win)
    assert win.queue is not None
    assert "CPU" in win.device_badge.text(), "헤더 배지에 디바이스 라벨 표시(FR-01-1)"


def test_drop_paths_add_jobs(qtbot, tmp_path: Path) -> None:
    win = MainWindow(device=CPU, infer=_fake)
    qtbot.addWidget(win)
    received: list[int] = []
    win.queue.jobs_reset.connect(lambda: received.append(1))
    win.export_bar.set_output_dir(tmp_path / "out")
    win.add_files([tmp_path / "a.wav", tmp_path / "b.mp3", tmp_path / "skip.xyz"])
    assert len(received) == 2, "지원 포맷 2개만 등록(.xyz 제외)"
    jobs = win.queue.jobs
    assert [j.source.name for j in jobs] == ["a.wav", "b.mp3"]
    assert jobs[0].mode == "2stem", "기본 탭(MR 빠른 생성)의 모드 적용"
    assert jobs[0].formats == ("wav",)
    assert jobs[0].output_dir == tmp_path / "out"


def test_workspace_tabs_present(qtbot) -> None:
    ws = Workspace()
    qtbot.addWidget(ws)
    assert ws.count() == 3
    assert not ws.isTabEnabled(2), "Phase 2 탭 비활성"
    assert "Phase 2" in ws.tabToolTip(2)


def test_workspace_exclude_from_checkboxes(qtbot) -> None:
    ws = Workspace()
    qtbot.addWidget(ws)
    ws.setCurrentIndex(1)  # 멀티 스템 탭
    assert ws.current_mode() == "6stem"
    assert ws.exclude() == {"vocals", "guitar"}, "기본 제외: vocals+guitar(FR-03-1)"


def test_export_bar_options(qtbot, tmp_path: Path) -> None:
    bar = ExportBar()
    qtbot.addWidget(bar)
    bar.set_output_dir(tmp_path)
    assert bar.output_dir() == tmp_path
    bar.set_checked(("wav", "mp3"))
    assert bar.options() == ("wav", "mp3")
    bar.set_checked(())
    assert bar.options() == ()


def test_settings_dialog_selection(qtbot) -> None:
    devices = [Device("dml", 0, "AMD Radeon RX 7600 (DirectML)"),
               Device("cpu", -1, "CPU")]
    dlg = SettingsDialog(devices)
    qtbot.addWidget(dlg)
    dlg.select_backend("cpu")
    assert dlg.chosen_device() == devices[1], "FR-01-2 수동 백엔드 선택"
    dlg.select_backend("auto")
    assert dlg.chosen_device() == devices[0], "자동 = 최적 디바이스"
