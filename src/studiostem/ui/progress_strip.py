"""현재 작업의 단계+진행률 스트립 — 중앙 탭(뷰어/전사 페이지)용."""
from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QProgressBar, QVBoxLayout, QWidget

from studiostem.pipeline.job import Job, JobStatus


class ProgressStrip(QWidget):
    """현재(또는 최근) 작업의 파일명·단계·진행률을 보여준다. 작업 없으면 숨김."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self._label = QLabel("")
        self._label.setProperty("role", "secondary")
        self._bar = QProgressBar()
        self._bar.setRange(0, 100)
        self._bar.setTextVisible(False)
        lay.addWidget(self._label)
        lay.addWidget(self._bar)
        self.setVisible(False)

    def set_job(self, job: Job | None) -> None:
        """작업 상태를 반영한다. None이면 숨긴다."""
        if job is None:
            self.setVisible(False)
            return
        self.setVisible(True)
        self._label.setText(f"{job.source.name} · {_state_text(job)}")
        self._bar.setValue(int(job.progress * 100))


def _state_text(job: Job) -> str:
    if job.status == JobStatus.RUNNING:
        return f"{job.stage or '처리 중'} {job.progress:.0%}"
    if job.status == JobStatus.DONE:
        return "완료"
    if job.status == JobStatus.FAILED:
        return f"실패 — {job.error[:80]}" if job.error else "실패"
    if job.status == JobStatus.CANCELLED:
        return "취소"
    return "대기"
