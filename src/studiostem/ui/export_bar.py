"""하단 내보내기 바: 포맷/경로/시작 (PRD §6-4, FR-05-2)."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

_DEFAULT_DIR = Path.home() / "Music" / "StudioStem"


class ExportBar(QWidget):
    start_clicked = Signal()
    open_folder_clicked = Signal()
    extract_audio_clicked = Signal()  # [영상 음원 추출] → MainWindow._extract_audio

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._dir = _DEFAULT_DIR
        lay = QVBoxLayout(self)
        fmt_row = QHBoxLayout()
        fmt_row.addWidget(QLabel("출력 포맷:"))
        self._checks: dict[str, QCheckBox] = {}
        for fmt, label in (("wav", "WAV"), ("mp3", "MP3 320kbps"), ("flac", "FLAC")):
            cb = QCheckBox(label)
            cb.setChecked(fmt == "wav")
            self._checks[fmt] = cb
            fmt_row.addWidget(cb)
        fmt_row.addStretch(1)
        lay.addLayout(fmt_row)

        path_row = QHBoxLayout()
        path_row.setSpacing(12)
        self._dir_label = QLabel(str(self._dir))
        self._dir_label.setObjectName("dirLabel")
        pick = QPushButton("저장 경로…")
        pick.clicked.connect(self._pick_dir)
        open_folder = QPushButton("결과 폴더 열기")
        open_folder.clicked.connect(self.open_folder_clicked.emit)
        path_row.addWidget(QLabel("저장 위치:"))
        path_row.addWidget(self._dir_label, 1)
        path_row.addWidget(pick)
        path_row.addWidget(open_folder)
        lay.addLayout(path_row)  # 경로 그룹 — 액션 그룹과 분리

        action_row = QHBoxLayout()
        action_row.setSpacing(12)
        # 모드는 탭이 아니라 여기서 명시 선택(2026-12-02 설계) — 시작 전 마지막으로 보는 자리
        self._mode = QComboBox()
        self._mode.addItem("MR 빠른 생성 (2스템)", "2stem")
        self._mode.addItem("멀티 스템 (6스템)", "6stem")
        self._mode.setToolTip("변환 모드 — 워크스페이스 탭과 무관하며, 음원을 대기열에 추가하는 시점의 선택이 적용됩니다")
        action_row.addWidget(QLabel("모드:"))
        action_row.addWidget(self._mode)
        action_row.addStretch(1)
        start = QPushButton("변환 시작")
        start.setObjectName("primary")  # 주 액션 단 하나
        start.clicked.connect(self.start_clicked.emit)
        extract_btn = QPushButton("영상 음원 추출")
        extract_btn.clicked.connect(self.extract_audio_clicked.emit)
        action_row.addStretch(1)
        action_row.addWidget(start)
        action_row.addWidget(extract_btn)
        lay.addLayout(action_row)
        self._extract_btn = extract_btn

    def options(self) -> tuple[str, ...]:
        """체크된 출력 포맷 순서대로 반환(FR-05-2)."""
        return tuple(fmt for fmt, cb in self._checks.items() if cb.isChecked())

    def mode(self) -> str:
        """선택된 변환 모드("2stem"|"6stem") 반환 — add_files가 큐 등록 시점에 Job에 고정."""
        return self._mode.currentData()

    def set_mode(self, mode: str) -> None:
        """해당 모드를 콤보에서 선택(테스트/설정 복원용). 알 수 없는 값은 무시."""
        idx = self._mode.findData(mode)
        if idx >= 0:
            self._mode.setCurrentIndex(idx)

    def set_checked(self, formats: tuple[str, ...] | list[str]) -> None:
        for fmt, cb in self._checks.items():
            cb.setChecked(fmt in formats)

    def output_dir(self) -> Path:
        self._dir.mkdir(parents=True, exist_ok=True)
        return self._dir

    def set_output_dir(self, path: Path) -> None:
        self._dir = Path(path)
        self._dir_label.setText(str(self._dir))

    def set_extract_enabled(self, enabled: bool) -> None:
        """추출 실행 중 중복 클릭을 막는다(긴 영상일수록 필수)."""
        self._extract_btn.setEnabled(enabled)

    def _pick_dir(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "저장 경로", str(self._dir))
        if d:
            self.set_output_dir(Path(d))
