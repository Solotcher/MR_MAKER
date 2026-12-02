"""메인 윈도우: 헤더 배지 + 좌측 대기열 + 중앙 탭 + 하단 내보내기 바 (PRD §6)."""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel,
                               QMainWindow, QPushButton, QVBoxLayout, QWidget)

from studiostem.pipeline.job import Job
from studiostem.pipeline.queue import BatchQueue, SeparationFn
from studiostem.separation.engine import Device, detect_devices
from studiostem.ui.export_bar import ExportBar
from studiostem.ui.queue_panel import QueuePanel
from studiostem.ui.workspace import Workspace

# 장치 상태 도트(이모지 대신 기하 도형 + 액센트 색): dml=녹색, cuda=앰버, cpu=회색
_BADGE_DOT = {"dml": "#34d17b", "cuda": "#e6a23c", "cpu": "#9aa0a6"}


def _badge_html(backend: str, label: str) -> str:
    color = _BADGE_DOT.get(backend, "#9aa0a6")
    return (f'<span style="color:{color};">●</span> '
            f'<span style="color:#9aa0a6;">{label}</span>')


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
        for d in devices:
            if d.backend == "dml":
                self._gpu_combo.addItem(d.label, userData=d)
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

    def select_gpu(self, index: int) -> None:
        """테스트/프로그래밍 방식 GPU 인덱스 선택(FR-01-2)."""
        for i in range(self._gpu_combo.count()):
            d = self._gpu_combo.itemData(i)
            if d is not None and d.index == index:
                self._gpu_combo.setCurrentIndex(i)
                return

    def chosen_device(self) -> Device:
        d = self._combo.currentData()
        if d == "auto":
            return self._devices[0]
        if isinstance(d, Device) and d.backend == "dml" and self._gpu_combo.count() > 0:
            sel = self._gpu_combo.currentData()
            if sel is not None:
                return sel
        return d


class MainWindow(QMainWindow):
    extract_done = Signal(int, int, str)  # (성공, 실패, 실패 사유) — 백그라운드 추출 완료 통지
    def __init__(self, device: Device | None = None,
                 infer: SeparationFn | None = None,
                 transcribe_engine: Callable | None = None) -> None:
        super().__init__()
        self.setWindowTitle("StudioStem AI — 로컬 MR 생성")
        self.resize(1100, 720)
        devices = detect_devices() or [Device("cpu", -1, "CPU")]
        self.selected_device = device or devices[0]
        self.queue = BatchQueue(device=self.selected_device, infer=infer,
                                transcribe_engine=transcribe_engine)

        # 헤더(상단 바): 타이틀 + 디바이스 배지 + 환경설정 (PRD §6-1)
        header = QWidget()
        h = QHBoxLayout(header)
        h.addWidget(QLabel("<b>StudioStem AI</b>"))
        self.device_badge = QLabel(_badge_html(self.selected_device.backend,
                                               self.selected_device.label))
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
        self.player_ab.position_changed.connect(self.view_ab.set_position)
        self.player_stems.position_changed.connect(self.view_stems.set_position)
        ab_widget = QWidget()
        ab_lay = QVBoxLayout(ab_widget)
        ab_lay.addLayout(self.workspace.ratio_row())  # 보컬 잔류 비율(공유 값)
        self._center_progress = []
        from studiostem.ui.progress_strip import ProgressStrip
        strip = ProgressStrip()
        self._center_progress.append(strip)
        ab_lay.addWidget(strip)
        ab_bar = QWidget()
        ab_h = QHBoxLayout(ab_bar)
        ab_play = QPushButton("재생")
        ab_pause = QPushButton("일시정지")
        ab_play.clicked.connect(self.player_ab.play)
        ab_pause.clicked.connect(self.player_ab.pause)
        ab_h.addWidget(ab_play)
        ab_h.addWidget(ab_pause)
        ab_h.addStretch(1)
        ab_lay.addWidget(ab_bar)
        ab_lay.addWidget(self.view_ab, 1)
        self.workspace.set_center_widget(0, ab_widget)
        stem_widget = QWidget()
        stem_lay = QVBoxLayout(stem_widget)
        stem_lay.addLayout(self.workspace.ratio_row())
        from studiostem.ui.progress_strip import ProgressStrip
        strip2 = ProgressStrip()
        self._center_progress.append(strip2)
        stem_lay.addWidget(strip2)
        stem_lay.addWidget(self.view_stems, 1)
        self._stem_controls_host = stem_lay
        self._mixer_controls = None
        self.workspace.set_center_widget(1, stem_widget)
        self.queue_panel.files_added.connect(self.add_files)
        self.export_bar.start_clicked.connect(self.queue.start)
        self.export_bar.open_folder_clicked.connect(self._open_output_folder)
        self.export_bar.extract_audio_clicked.connect(self._extract_audio)
        self.extract_done.connect(self._on_extract_done)
        self._center_progress.append(self.workspace.p2_strip)
        self.queue.job_updated.connect(self._update_center_progress)
        self.queue.jobs_reset.connect(self._update_center_progress)

        central = QWidget()
        v = QVBoxLayout(central)
        v.addWidget(header)
        body = QHBoxLayout()
        body.addWidget(self.queue_panel, 1)
        body.addWidget(self.workspace, 3)
        v.addLayout(body, 1)
        v.addWidget(self.export_bar)
        self.setCentralWidget(central)

        # 크로스스레드 시그널은 바운드 메서드로 연결 — 창 소멸 후 람다 호출 방지
        self.queue.notice.connect(self._show_notice)
        self.queue.job_updated.connect(self._on_job_updated)
        self.workspace.midi_extract_clicked.connect(self.run_transcription)

    def _show_notice(self, msg: str) -> None:
        self.statusBar().showMessage(msg, 8000)

    def _update_center_progress(self, *_args) -> None:
        """중앙 탭 3곳의 진행 스트립을 현재 작업 기준으로 갱신한다.

        현재 작업 = 처리 중인 마지막 작업, 없으면 최근 작업(완료 상태 유지).
        """
        from studiostem.pipeline.job import JobStatus
        jobs = self.queue.jobs
        running = [j for j in jobs if j.status == JobStatus.RUNNING]
        current = running[-1] if running else (jobs[-1] if jobs else None)
        for strip in self._center_progress:
            strip.set_job(current)

    def _on_job_updated(self, row: int) -> None:
        """작업 완료 시 결과를 파형 뷰어/플레이어에 로드한다(FR-05-1)."""
        jobs = self.queue.jobs
        if row >= len(jobs):
            return
        job = jobs[row]
        if job.status.name != "DONE" or not job.stems:
            return
        try:
            from studiostem.audio.io import decode
            original = decode(job.source)
            self.view_ab.set_track("원본", original)
            self.player_ab.load({"원본": original})
            mr_buf = next((decode(p) for p in job.outputs
                           if "_MR" in p.stem and p.suffix == ".wav"), None)
            if mr_buf is not None:
                self.view_ab.set_track("MR", mr_buf)
                self.player_ab.load({"원본": original, "MR": mr_buf})
            for name, buf in job.stems.items():
                self.view_stems.set_track(name, buf)
            self.player_stems.load(dict(job.stems))
            self._build_stem_controls()
        except Exception:  # noqa: BLE001 — 뷰어 로딩 실패가 작업 상태를 훼손하지 않게
            pass

    def _build_stem_controls(self) -> None:
        """멀티트랙 믹서 컨트롤: 재생/일시정지 + 트랙별 Solo/Mute (PRD §6-3)."""
        old = self._mixer_controls
        if old is not None:
            old.setParent(None)
            old.deleteLater()
        bar = QWidget()
        h = QHBoxLayout(bar)
        h.setContentsMargins(0, 0, 0, 0)
        play = QPushButton("재생")
        pause = QPushButton("일시정지")
        play.clicked.connect(self.player_stems.play)
        pause.clicked.connect(self.player_stems.pause)
        h.addWidget(play)
        h.addWidget(pause)
        for name in self.view_stems.track_names():
            s_btn = QPushButton(f"S:{name}")
            s_btn.clicked.connect(lambda _=False, n=name: self.player_stems.solo(n))
            m_btn = QPushButton(f"M:{name}")
            m_btn.clicked.connect(lambda _=False, n=name:
                                  self.player_stems.set_mute(n, n not in self.player_stems._muted))
            h.addWidget(s_btn)
            h.addWidget(m_btn)
        h.addStretch(1)
        self._mixer_controls = bar
        self._stem_controls_host.insertWidget(0, bar)

    def add_files(self, paths: list[Path]) -> None:
        """DnD/파일 대화상자 공통 진입점. 지원 포맷만 등록(FR-02-1)."""
        from studiostem.audio.io import SUPPORTED_EXTS

        mode = self.export_bar.mode()  # 모드는 시작 바의 명시 선택 — 탭과 무관
        exclude = self.workspace.exclude() if mode == "6stem" else {"vocals"}
        formats = self.export_bar.options()
        out_dir = self.export_bar.output_dir()
        for p in paths:
            if p.suffix.lower() not in SUPPORTED_EXTS:
                continue
            job = Job(source=p, mode=mode, exclude=set(exclude),
                      output_dir=out_dir, formats=formats,
                      vocal_ratio=self.workspace.vocal_ratio())
            try:
                job.info = self.queue_panel.describe(p)  # FR-02-2 메타데이터 표시
            except Exception:  # noqa: BLE001 — 메타데이터 실패가 등록을 막지 않게
                job.info = ""
            self.queue.add(job)

    def _open_settings(self) -> None:
        dlg = SettingsDialog(detect_devices() or [Device("cpu", -1, "CPU")], self)
        if dlg.exec():
            self.selected_device = dlg.chosen_device()
            self.queue.set_device(self.selected_device)
            self.device_badge.setText(_badge_html(self.selected_device.backend,
                                                  self.selected_device.label))

    def _open_output_folder(self) -> None:
        import os
        os.startfile(self.export_bar.output_dir())  # noqa: S606 — Windows 탐색기 열기

    def _extract_audio(self) -> None:
        """영상 파일에서 오디오 트랙만 mp3로 저장한다(설계 B).

        긴 영상(장편 YouTube 리립)을 감안해 백그라운드 스레드에서 실행한다 —
        GUI 블로킹은 응답 없음 상태를 만들므로 금지.
        """
        from PySide6.QtCore import QRunnable, QThreadPool
        from PySide6.QtWidgets import QFileDialog

        vids, _ = QFileDialog.getOpenFileNames(
            self, "영상 음원 추출", "",
            "영상 (*.mp4 *.mkv *.mov *.webm *.avi *.m4v)")
        if not vids:
            return
        out_dir = self.export_bar.output_dir()
        self.export_bar.set_extract_enabled(False)
        self.statusBar().showMessage(f"음원 추출 중… {len(vids)}개", 8000)
        win = self

        class _Runner(QRunnable):
            def run(self) -> None:
                ok = fail = 0
                reasons: list[str] = []
                from studiostem.audio.io import extract_audio
                for v in vids:
                    try:
                        extract_audio(Path(v), out_dir / f"{Path(v).stem}.mp3")
                        ok += 1
                    except Exception as e:  # noqa: BLE001 — 개별 실패는 나머지를 막지 않는다
                        fail += 1
                        first = str(e).splitlines()[0] if str(e) else ""
                        reasons.append(f"{Path(v).name}: {first[:60]}")
                try:
                    win.extract_done.emit(ok, fail, " · ".join(reasons))
                except RuntimeError:
                    pass  # 창이 먼저 닫힌 경우 — 통지를 조용히 포기

        QThreadPool.globalInstance().start(_Runner())

    def _on_extract_done(self, ok: int, fail: int, reasons: str = "") -> None:
        self.export_bar.set_extract_enabled(True)
        msg = f"음원 추출 완료 {ok}건 / 실패 {fail}건"
        if reasons:
            msg += f" — {reasons}"
        self.statusBar().showMessage(msg, 8000)

    def run_transcription(self) -> None:
        """완료된 분리 결과(최근 1개)의 스템을 MIDI/MusicXML로 전사한다(FR-04)."""
        from studiostem.pipeline.job import JobStatus
        done = [j for j in self.queue.jobs
                if j.status == JobStatus.DONE and j.stems]
        if not done:
            self.statusBar().showMessage("먼저 분리를 완료하십시오 — 전사할 스템이 없습니다", 8000)
            return
        job = done[-1]
        job.transcribe_formats = ("midi", "musicxml")
        job.quantize = self.workspace.quantize()
        job.stage = ""  # 전사 단계 재실행 — 단계 표시 리셋
        job.status = JobStatus.QUEUED  # 전사 단계 재실행(오디오 outputs는 유지)
        self.queue.start()
