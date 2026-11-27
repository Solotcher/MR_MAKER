"""중앙 워크스페이스: 작업 모드 탭 (PRD §6-3)."""
from __future__ import annotations

from PySide6.QtWidgets import QCheckBox, QLabel, QVBoxLayout, QWidget, QTabWidget

from studiostem.separation.engine import STEMS_6

MODE_2STEM = "2stem"
MODE_6STEM = "6stem"
DEFAULT_EXCLUDE = {"vocals", "guitar"}  # FR-03-1: 보컬+기타 제외 반주 기본값


class Workspace(QTabWidget):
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
        # 탭 2: Phase 2 (비활성)
        p2 = QWidget()
        QVBoxLayout(p2).addWidget(QLabel("Phase 2에서 제공될 채보 워크스페이스입니다."))
        self.addTab(p2, "트랙별 MIDI·악보 추출")
        self.setTabEnabled(2, False)
        self.setTabToolTip(2, "Phase 2 예정")

    def current_mode(self) -> str:
        return MODE_6STEM if self.currentIndex() == 1 else MODE_2STEM

    def exclude(self) -> set[str]:
        return {s for s, cb in self._checks.items() if not cb.isChecked()}

    def set_center_widget(self, tab_index: int, widget: QWidget) -> None:
        """기존 탭 페이지를 교체한다(Task 7 파형 뷰어 삽입용)."""
        self.removeTab(tab_index)
        self.insertTab(tab_index, widget, "멀티 스템 & 커스텀 믹스" if tab_index == 1
                       else "MR 빠른 생성")
