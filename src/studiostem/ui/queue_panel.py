"""좌측 작업 대기열 패널: 목록 + 드래그 앤 드롭 (PRD §6-2, FR-02-1/2/3)."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QAbstractListModel, QModelIndex, QRectF, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QLabel, QListView,
                               QPushButton, QStyledItemDelegate, QVBoxLayout,
                               QWidget)

from studiostem.audio.io import SUPPORTED_EXTS, metadata
from studiostem.pipeline.job import Job, JobStatus
from studiostem.pipeline.queue import BatchQueue

_ACCENT = "#e6a23c"

_STATUS_KO = {
    JobStatus.QUEUED: "대기",
    JobStatus.RUNNING: "처리 중",
    JobStatus.DONE: "완료",
    JobStatus.FAILED: "실패",
    JobStatus.CANCELLED: "취소",
}


class QueueModel(QAbstractListModel):
    def __init__(self, queue: BatchQueue, parent=None) -> None:
        super().__init__(parent)
        self._queue = queue
        queue.jobs_reset.connect(self._reset)
        queue.job_updated.connect(self._touch)

    def _reset(self) -> None:
        self.beginResetModel()
        self.endResetModel()

    def _touch(self, row: int) -> None:
        self.dataChanged.emit(self.index(row), self.index(row))

    def rowCount(self, parent: QModelIndex | None = None) -> int:
        return len(self._queue.jobs)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or role != Qt.ItemDataRole.DisplayRole:
            return None
        job = self._queue.jobs[index.row()]
        meta = (f" {job.stage} {job.progress:.0%}" if job.stage
                else f" {job.progress:.0%}") if job.status == JobStatus.RUNNING else ""
        err = f" — {job.error}" if job.error else ""
        info = f" · {job.info}" if job.info else ""
        return f"{job.source.name}{info} · {_STATUS_KO[job.status]}{meta}{err}"


class ProgressDelegate(QStyledItemDelegate):
    """처리 중 행의 하단에 단색 진행 바를 그린다(시그니처 모먼트)."""

    def paint(self, painter, option, index) -> None:
        super().paint(painter, option, index)
        job = index.data(Qt.ItemDataRole.DisplayRole)
        if job is None:
            return
        row_text = job
        if "처리 중" not in row_text:
            return
        # QueueModel.data는 "파일명 … 처리 중 NN% …" — NN%를 다시 읽는다
        import re

        m = re.search(r"(\d+)%", row_text)
        if not m:
            return
        rect: QRectF = option.rect
        bar = rect.adjusted(8, rect.height() - 6, -8, -2)
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#3a3f46"))
        painter.drawRoundedRect(bar, 2, 2)
        painter.setBrush(QColor(_ACCENT))
        w = max(bar.width() * int(m[1]) / 100.0, 2)
        painter.drawRoundedRect(bar.adjusted(0, 0, w - bar.width(), 0), 2, 2)
        painter.restore()


class QueuePanel(QWidget):
    files_added = Signal(list)  # list[Path]

    def __init__(self, queue: BatchQueue, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._queue = queue
        self.setAcceptDrops(True)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("파일을 여기에 끌어다 놓기"))
        self._list = QListView()
        self._list.setModel(QueueModel(queue, self))
        self._list.setItemDelegate(ProgressDelegate(self._list))
        self._list.setWordWrap(True)  # 파일명+메타+진행률이 길어도 화면 안에 보인다
        self._list.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self._list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._list.customContextMenuRequested.connect(self._context_menu)
        # ── 상세 패널: 선택 작업의 단계/진행률/산출물/오류 ─────────────────────
        detail = QWidget()
        d_lay = QVBoxLayout(detail)
        d_lay.setContentsMargins(4, 4, 4, 4)
        d_lay.setSpacing(4)
        self._detail_file = QLabel("")
        self._detail_state = QLabel("")
        self._detail_state.setProperty("role", "secondary")
        self._detail_outputs = QLabel("")
        self._detail_outputs.setProperty("role", "muted")
        self._detail_outputs.setWordWrap(True)
        d_lay.addWidget(self._detail_file)
        d_lay.addWidget(self._detail_state)
        d_lay.addWidget(self._detail_outputs)
        self._detail = detail
        lay.addWidget(detail)
        self._detail.setVisible(False)

        self._empty_hint = QLabel("음원·영상 파일을 여기에 끌어다 놓으세요", self._list)
        self._empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_hint.setProperty("role", "muted")
        self._empty_hint.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        from PySide6.QtGui import QKeySequence, QShortcut
        QShortcut(QKeySequence(Qt.Key.Key_Delete), self._list,
                  context=Qt.ShortcutContext.WidgetWithChildrenShortcut,
                  activated=lambda: self._remove_row(self._list.currentIndex().row()))
        lay.addWidget(self._list, 1)
        queue.jobs_reset.connect(self._update_empty)
        queue.jobs_reset.connect(self._refresh_detail)
        queue.job_updated.connect(self._refresh_detail)  # 선택 행 기준으로 갱신
        self._list.selectionModel().currentRowChanged.connect(
            lambda cur, _prev: self._touch_detail(cur.row()))
        self._update_empty()
        self._refresh_detail()
        btn_row = QHBoxLayout()
        add_btn = QPushButton("파일 추가")
        add_btn.clicked.connect(self._pick_files)
        btn_row.addWidget(add_btn)
        btn_row.addStretch(1)
        lay.addLayout(btn_row)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._update_empty()

    def _touch_empty(self, _row: int) -> None:
        self._update_empty()

    def _refresh_detail(self, _row: int = -1) -> None:
        """갱신은 항상 '현재 선택 행' 기준 — 진행 emit이 선택을 강탈하지 않는다."""
        self._touch_detail(self._list.currentIndex().row())

    def _touch_detail(self, row: int) -> None:
        """선택 작업의 상세(단계/산출물/오류)를 갱신한다. row=-1이면 숨긴다."""
        jobs = self._queue.jobs
        if row < 0 or row >= len(jobs):
            self._detail.setVisible(False)
            return
        job = jobs[row]
        self._detail.setVisible(True)
        self._detail_file.setText(job.source.name)
        state = _STATUS_KO[job.status]
        if job.status == JobStatus.RUNNING:
            state = f"{job.stage} {job.progress:.0%}" if job.stage \
                else f"{job.progress:.0%}"
        elif job.status == JobStatus.FAILED and job.error:
            state = f"실패 — {job.error}"
        self._detail_state.setText(state)
        outs = "\n".join(
            f"{p.name} {'✓' if p.exists() else '✗'}" for p in job.outputs)
        self._detail_outputs.setText(outs or "산출물 없음")

    def _update_empty(self) -> None:
        """빈 큐일 때만 안내 문구를 목록 중앙에 표시한다."""
        visible = not self._queue.jobs
        self._empty_hint.setVisible(visible)
        if visible:
            self._empty_hint.setGeometry(self._list.rect())

    def _context_menu(self, pos) -> None:
        """대기열 항목 우클릭: 취소/재시도/우선순위/제거 (FR-02-3)."""
        idx = self._list.indexAt(pos)
        if not idx.isValid():
            return
        from PySide6.QtWidgets import QMenu
        menu = QMenu(self)
        menu.addAction("취소", lambda: self.cancel_row(idx.row()))
        menu.addAction("재시도", lambda: self.retry_row(idx.row()))
        menu.addAction("위로", lambda: self.move_row(idx.row(), -1))
        menu.addAction("아래로", lambda: self.move_row(idx.row(), +1))
        menu.addSeparator()
        running = self._queue.jobs[idx.row()].status == JobStatus.RUNNING
        act = menu.addAction("대기열에서 제거", lambda: self._remove_row(idx.row()))
        act.setEnabled(not running)  # 처리 중은 먼저 취소 필요
        menu.addAction("대기열 비우기", self._queue.clear)
        menu.exec(self._list.viewport().mapToGlobal(pos))

    def _remove_row(self, row: int) -> None:
        self._queue.remove(row)

    def cancel_row(self, row: int) -> None:
        self._queue.cancel(row)

    def retry_row(self, row: int) -> None:
        self._queue.retry(row)

    def move_row(self, row: int, delta: int) -> None:
        self._queue.move(row, delta)

    def _pick_files(self) -> None:
        exts = " ".join(f"*{e}" for e in sorted(SUPPORTED_EXTS))
        paths, _ = QFileDialog.getOpenFileNames(self, "음원 추가", "", f"미디어 ({exts})")
        if paths:
            self.files_added.emit([Path(p) for p in paths])

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:  # noqa: N802
        paths = []
        for url in event.mimeData().urls():
            p = Path(url.toLocalFile())
            if p.suffix.lower() in SUPPORTED_EXTS:
                paths.append(p)
        if paths:
            self.files_added.emit(paths)

    def describe(self, path: Path) -> str:
        """FR-02-2 메타데이터 요약(재생 시간/샘플레이트/채널)."""
        m = metadata(path)
        return f"{m.duration_s:.1f}s · {m.sample_rate}Hz · {m.channels}ch"
