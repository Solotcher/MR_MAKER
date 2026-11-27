"""중앙 워크스페이스: 작업 모드 탭 (PRD §6-3, FR-04)."""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QLabel, QPushButton,
                               QVBoxLayout, QWidget, QTabWidget)

from studiostem.separation.engine import STEMS_6

MODE_2STEM = "2stem"
MODE_6STEM = "6stem"
DEFAULT_EXCLUDE = {"vocals", "guitar"}  # FR-03-1: 보컬+기타 제외 반주 기본값

_QUANTIZE_LABELS = [("none", "없음(원본 타이밍)"), ("8th", "1/8박"), ("16th", "1/16박")]


class Workspace(QTabWidget):
    midi_extract_clicked = Signal()  # [MIDI 추출] 버튼 → MainWindow.run_transcription

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        # 탭 0: MR 빠른 생성
        quick = QWidget()
        QVBoxLayout(quick).addWidget(QLabel("음원을 대기열에 추가하면 보컬/MR 2-스템으로 분리합니다."))
        self.addTab(quick, "MR 빠른 생성")
        # 탭 1: 멀티 스템 & 커스텀 믹스
        multi = QWidget()
        lay = QVBoxLayout(multi)
        lay.addWidget(QLabel("MR에 포함하지 않을 트랙을 제외하십시오."))
        self._checks: dict[str, QCheckBox] = {}
        for stem in STEMS_6:
            cb = QCheckBox(stem)
            cb.setChecked(stem not in DEFAULT_EXCLUDE)
            self._checks[stem] = cb
            lay.addWidget(cb)
        lay.addStretch(1)
        self.addTab(multi, "멀티 스템 & 커스텀 믹스")
        # 탭 2: 트랙별 MIDI·악보 추출 (Phase 2 활성)
        p2 = QWidget()
        p2_lay = QVBoxLayout(p2)
        p2_lay.addWidget(QLabel(
            "완료된 분리 결과의 스템을 MIDI와 MusicXML로 변환합니다.\n"
            "결과는 큐베이스에 드래그해 바로 쓸 수 있습니다(트랙별 .mid + 통합 .mid + .musicxml)."))
        quant_row = QVBoxLayout()
        quant_row.addWidget(QLabel("양자화(기록된 노트 타이밍을 그리드에 맞춤):"))
        self._quantize_combo = QComboBox()
        for value, label in _QUANTIZE_LABELS:
            self._quantize_combo.addItem(label, userData=value)
        quant_row.addWidget(self._quantize_combo)
        p2_lay.addLayout(quant_row)
        extract_btn = QPushButton("MIDI 추출")
        extract_btn.clicked.connect(self.midi_extract_clicked.emit)
        p2_lay.addWidget(extract_btn)
        p2_lay.addStretch(1)
        self.addTab(p2, "트랙별 MIDI·악보 추출")

    def current_mode(self) -> str:
        return MODE_6STEM if self.currentIndex() == 1 else MODE_2STEM

    def quantize(self) -> str:
        """선택된 양자화 그리드(FR-04-2): none|8th|16th."""
        return self._quantize_combo.currentData()

    def exclude(self) -> set[str]:
        return {s for s, cb in self._checks.items() if not cb.isChecked()}

    def set_center_widget(self, tab_index: int, widget: QWidget) -> None:
        """기존 탭 페이지를 교체한다(Task 7 파형 뷰어 삽입용)."""
        self.removeTab(tab_index)
        self.insertTab(tab_index, widget, "멀티 스템 & 커스텀 믹스" if tab_index == 1
                       else "MR 빠른 생성")
