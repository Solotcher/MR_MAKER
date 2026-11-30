"""앱 테마: 짙은 그래파이트 표면 + 액센트 1개 (언슬롭 방향 2026-11-28).

세계 = 스튜디오 랙·장비: 차분한 어두운 표면, 헤어라인 경계, 액센트는
주 액션(변환 시작)과 진행에만 쓴다. 간격은 4px 리듬.
"""
from __future__ import annotations

from PySide6.QtWidgets import QApplication

ACCENT = "#e6a23c"
_BG = "#1f2124"
_SURFACE = "#26292d"
_SURFACE_2 = "#2d3136"
_BORDER = "rgba(255,255,255,0.08)"
_TEXT = "#e8eaed"
_TEXT_2 = "#9aa0a6"
_TEXT_3 = "#6b7075"

APP_QSS = f"""
QWidget {{
    background: {_BG};
    color: {_TEXT};
    font-family: "맑은 고딕", "Malgun Gothic", sans-serif;
    font-size: 9pt;
}}
QLabel {{ background: transparent; color: {_TEXT}; }}
QLabel[role="secondary"] {{ color: {_TEXT_2}; }}
QLabel[role="muted"] {{ color: {_TEXT_3}; }}

QPushButton {{
    background: {_SURFACE_2};
    color: {_TEXT};
    border: 1px solid {_BORDER};
    border-radius: 8px;
    padding: 6px 14px;
}}
QPushButton:hover {{ background: #34383e; }}
QPushButton:pressed {{ background: #3a3f46; }}
QPushButton:disabled {{ color: {_TEXT_3}; background: {_SURFACE}; }}
QPushButton#primary {{
    background: {ACCENT};
    color: {_BG};
    font-weight: 600;
    border: none;
}}
QPushButton#primary:hover {{ background: #f0b258; }}
QPushButton#primary:disabled {{ background: #6b5a37; color: #3a3328; }}

QCheckBox {{ background: transparent; color: {_TEXT_2}; spacing: 8px; }}
QCheckBox::indicator {{
    width: 16px; height: 16px;
    border: 1px solid {_BORDER};
    border-radius: 4px;
    background: {_SURFACE_2};
}}
QCheckBox::indicator:checked {{
    background: {ACCENT};
    border-color: {ACCENT};
}}

QComboBox {{
    background: {_SURFACE_2};
    border: 1px solid {_BORDER};
    border-radius: 8px;
    padding: 5px 10px;
}}
QComboBox QAbstractItemView {{
    background: {_SURFACE};
    selection-background-color: {_SURFACE_2};
}}

QListView {{
    background: {_SURFACE};
    border: 1px solid {_BORDER};
    border-radius: 12px;
    padding: 8px;
}}
QListView::item {{ padding: 8px; border-radius: 8px; }}
QListView::item:selected {{ background: {_SURFACE_2}; }}

QTabWidget::pane {{
    background: {_SURFACE};
    border: 1px solid {_BORDER};
    border-radius: 12px;
}}
QTabBar::tab {{
    background: transparent;
    color: {_TEXT_2};
    padding: 8px 16px;
    border-bottom: 2px solid transparent;
}}
QTabBar::tab:selected {{ color: {_TEXT}; border-bottom: 2px solid {ACCENT}; }}
QTabBar::tab:hover {{ color: {_TEXT}; }}

QStatusBar {{ background: {_SURFACE}; color: {_TEXT_2}; }}
QProgressBar {{
    background: {_SURFACE_2};
    border: 1px solid {_BORDER};
    border-radius: 6px;
    height: 14px;
    text-align: center;
    color: {_TEXT_2};
}}
QProgressBar::chunk {{
    background: {ACCENT};
    border-radius: 5px;
}}
QScrollBar:vertical {{
    background: transparent; width: 10px; margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: {_SURFACE_2}; border-radius: 4px; min-height: 24px;
}}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{
    background: {_SURFACE_2}; border-radius: 4px; min-width: 24px;
}}
"""


def apply_theme(app: QApplication) -> None:
    """앱 전체 QSS를 적용한다(멱등)."""
    app.setStyleSheet(APP_QSS)
