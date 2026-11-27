"""메인 윈도우: 헤더 배지 + 좌측 대기열 + 중앙 탭 + 하단 내보내기 바 (PRD §6)."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel,
                               QMainWindow, QPushButton, QVBoxLayout, QWidget)

from studiostem.pipeline.job import Job
from studiostem.pipeline.queue import BatchQueue, SeparationFn
from studiostem.separation.engine import Device, detect_devices
from studiostem.ui.export_bar import ExportBar
from studiostem.ui.queue_panel import QueuePanel
from studiostem.ui.workspace import Workspace

_BADGE_DOT = {"dml": "🟢", "cuda": "🟡", "cpu": "⚪"}


class SettingsDialog(QDialog):
    """백엔드/디바이스 수동 선택 (FR-01-2)."""

    def __init__(self, devices: list[Device], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("환경설정 — 추론 장치")
        self._devices = devices
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("실행 장치"))
        self._combo = QComboBox()
        self._combo.addItem("자동 (권장)", userData="auto")
        for d in devices:
            tag = {"dml": "AMD/DirectML", "cuda": "NVIDIA/CUDA", "cpu": "CPU 전용"}[d.backend]
            self._combo.addItem(f"{tag} — {d.label}", userData=d)
        self._gpu_combo = QComboBox()
        lay.addWidget(self._combo)
        lay.addWidget(QLabel("GPU 인덱스 (내장/외장 선택)"))
        for i, d in enumerate(devices):
            if d.backend == "dml":
                self._gpu_combo.addItem(f"{i}: {d.label}", userData=i)
        self._gpu_combo.setEnabled(self._gpu_combo.count() > 1)
        lay.addWidget(self._gpu_combo)
        ok = QPushButton("확인")
        ok.clicked.connect(self.accept)
        lay.addWidget(ok)

    def select_backend(self, key: str) -> None:
        """테스트/프로그래밍 방식 선택: "auto" | "dml" | "cuda" | "cpu"."""
        for i in range(self._combo.count()):
            d = self._combo.itemData(i)
            if (key == "auto" and d == "auto") or getattr(d, "backend", None) == key:
                self._combo.setCurrentIndex(i)
                return

    def chosen_device(self) -> Device:
        d = self._combo.currentData()
        if d == "auto":
            return self._devices[0]
        return d


class MainWindow(QMainWindow):
    def __init__(self, device: Device | None = None,
                 infer: SeparationFn | None = None) -> None:
        super().__init__()
        self.setWindowTitle("StudioStem AI — 로컬 MR 생성")
        self.resize(1100, 720)
        devices = detect_devices() or [Device("cpu", -1, "CPU")]
        self.selected_device = device or devices[0]
        self.queue = BatchQueue(device=self.selected_device, infer=infer)

        # 헤더(상단 바): 타이틀 + 디바이스 배지 + 환경설정 (PRD §6-1)
        header = QWidget()
        h = QHBoxLayout(header)
        h.addWidget(QLabel("<b>StudioStem AI</b>"))
        self.device_badge = QLabel(
            f"{_BADGE_DOT.get(self.selected_device.backend, '⚪')} {self.selected_device.label}")
        h.addWidget(self.device_badge)
        h.addStretch(1)
        settings_btn = QPushButton("환경설정")
        settings_btn.clicked.connect(self._open_settings)
        h.addWidget(settings_btn)

        self.workspace = Workspace()
        self.export_bar = ExportBar()
        self.queue_panel = QueuePanel(self.queue)

        # 파형 뷰어 + A/B 플레이어(FR-05-1): 탭 0 = 원본/MR, 탭 1 = 개별 스템
        from studiostem.ui.waveform import Player, WaveformView
        self.view_ab = WaveformView()
        self.player_ab = Player(self)
        self.view_stems = WaveformView()
        self.player_stems = Player(self)
        ab_widget = QWidget()
        ab_lay = QVBoxLayout(ab_widget)
        ab_lay.addWidget(self.view_ab, 1)
        self.workspace.set_center_widget(0, ab_widget)
        stem_widget = QWidget()
        stem_lay = QVBoxLayout(stem_widget)
        stem_lay.addWidget(self.view_stems, 1)
        self.workspace.set_center_widget(1, stem_widget)
        self.queue_panel.files_added.connect(self.add_files)
        self.export_bar.start_clicked.connect(self.queue.start)
        self.export_bar.open_folder_clicked.connect(self._open_output_folder)

        central = QWidget()
        v = QVBoxLayout(central)
        v.addWidget(header)
        body = QHBoxLayout()
        body.addWidget(self.queue_panel, 1)
        body.addWidget(self.workspace, 3)
        v.addLayout(body, 1)
        v.addWidget(self.export_bar)
        self.setCentralWidget(central)

        self.queue.notice.connect(lambda msg: self.statusBar().showMessage(msg, 8000))

    def add_files(self, paths: list[Path]) -> None:
        """DnD/파일 대화상자 공통 진입점. 지원 포맷만 등록(FR-02-1)."""
        from studiostem.audio.io import SUPPORTED_EXTS

        mode = self.workspace.current_mode()
        exclude = self.workspace.exclude() if mode == "6stem" else {"vocals"}
        formats = self.export_bar.options()
        out_dir = self.export_bar.output_dir()
        for p in paths:
            if p.suffix.lower() not in SUPPORTED_EXTS:
                continue
            self.queue.add(Job(source=p, mode=mode, exclude=set(exclude),
                               output_dir=out_dir, formats=formats))

    def _open_settings(self) -> None:
        dlg = SettingsDialog(detect_devices() or [Device("cpu", -1, "CPU")], self)
        if dlg.exec():
            self.selected_device = dlg.chosen_device()
            self.queue.set_device(self.selected_device)
            self.device_badge.setText(
                f"{_BADGE_DOT.get(self.selected_device.backend, '⚪')} {self.selected_device.label}")

    def _open_output_folder(self) -> None:
        import os
        os.startfile(self.export_bar.output_dir())  # noqa: S606 — Windows 탐색기 열기
