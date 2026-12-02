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
    assert ws.isTabEnabled(2), "Phase 2 탭 활성화"
    assert "MIDI" in ws.tabText(2)


def test_workspace_exclude_from_checkboxes(qtbot) -> None:
    ws = Workspace()
    qtbot.addWidget(ws)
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


# ── Task 7: 파형 뷰어 + A/B 플레이어 (FR-05-1) ───────────────────────────────

import numpy as np  # noqa: E402

from studiostem.audio.io import AudioBuffer  # noqa: E402
from studiostem.ui.waveform import Player, WaveformView, waveform_peaks  # noqa: E402

SR = 44100


def _stereo(n: int = SR, amp: float = 0.5) -> AudioBuffer:
    t = np.arange(n) / SR
    x = amp * np.sin(2 * np.pi * 440 * t)
    return AudioBuffer(np.stack([x, x]).astype(np.float32), SR)


def test_waveform_peaks_shape_and_range() -> None:
    peaks = waveform_peaks(_stereo().samples, 100)
    assert peaks.shape == (100, 2)
    assert np.all(peaks[:, 0] <= peaks[:, 1]), "min <= max"
    assert np.all(np.abs(peaks) <= 1.0 + 1e-6)


def test_waveform_view_accepts_tracks(qtbot) -> None:
    view = WaveformView()
    qtbot.addWidget(view)
    view.set_track("원본", _stereo())
    view.set_track("MR", _stereo(0.2))
    view.set_position(1.5)
    assert view.track_names() == ["원본", "MR"]


def _has_audio_output() -> bool:
    from PySide6.QtMultimedia import QMediaDevices
    return len(QMediaDevices.audioOutputs()) > 0


def test_player_mute_no_restart(qtbot) -> None:
    if not _has_audio_output():
        pytest.skip("오디오 출력 장치 없음")
    p = Player()
    p.load({"원본": _stereo(), "MR": _stereo(0.2)})
    p.play()
    qtbot.wait(100)
    p.set_mute("원본", True)
    assert p._sinks["원본"].volume() == 0.0, "재생 재시작 없이 뮤트 전환(FR-05-1)"
    assert p._sinks["MR"].volume() == 1.0


def test_player_solo_and_seek(qtbot) -> None:
    if not _has_audio_output():
        pytest.skip("오디오 출력 장치 없음")
    p = Player()
    p.load({"원본": _stereo(n=SR * 3), "MR": _stereo(n=SR * 3, amp=0.2)})
    p.play()
    with qtbot.waitSignal(p.position_changed, timeout=2000) as blocker:
        p.seek(1.5)
    assert blocker.args and abs(blocker.args[0] - 1.5) < 0.2
    p.solo("MR")
    assert p._sinks["MR"].volume() == 1.0
    assert p._sinks["원본"].volume() == 0.0, "솔로: 나머지 전부 뮤트"


# ── Task 8: 내보내기 연결 + 토스트 + 완료 시 뷰어 로드 ────────────────────────

import wave as _wave  # noqa: E402

from studiostem.pipeline.job import JobStatus  # noqa: E402
from studiostem.separation.engine import STEMS_6  # noqa: E402


def _make_src_wav(path: Path, dur: float = 1.0, sr: int = SR) -> None:
    t = np.arange(int(sr * dur)) / sr
    x = (0.2 * np.sin(2 * np.pi * 220 * t) * 32767).astype("<i2")
    path.parent.mkdir(parents=True, exist_ok=True)
    with _wave.open(str(path), "wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(sr)
        wf.writeframes(np.stack([x, x]).T.tobytes())


def _good_separation(buf, mode, device):
    n = buf.samples.shape[1]
    t = np.arange(n) / SR
    x = (0.1 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
    one = AudioBuffer(np.stack([x, x]), SR)
    return {k: one for k in STEMS_6}


def test_start_button_enqueues_and_processes(qtbot, tmp_path: Path) -> None:
    src = tmp_path / "in.wav"
    _make_src_wav(src)
    win = MainWindow(device=CPU, infer=_good_separation)
    qtbot.addWidget(win)
    win.export_bar.set_output_dir(tmp_path / "out")
    win.add_files([src])
    win.export_bar.start_clicked.emit()  # [변환 시작] 클릭과 동일
    qtbot.waitUntil(lambda: win.queue.jobs and
                    win.queue.jobs[0].status == JobStatus.DONE, timeout=20000)
    assert (tmp_path / "out" / "in_MR.wav").exists()


def test_notice_shows_toast(qtbot) -> None:
    win = MainWindow(device=CPU, infer=_good_separation)
    qtbot.addWidget(win)
    win.queue.notice.emit("song.wav: CPU로 재처리 완료")
    assert "재처리" in win.statusBar().currentMessage(), "notice → 상태바 토스트(FR-01-3)"


def test_done_loads_viewers(qtbot, tmp_path: Path) -> None:
    src = tmp_path / "in2.wav"
    _make_src_wav(src)
    win = MainWindow(device=CPU, infer=_good_separation)
    qtbot.addWidget(win)
    win.export_bar.set_output_dir(tmp_path / "out")
    win.add_files([src])
    win.export_bar.start_clicked.emit()
    qtbot.waitUntil(lambda: win.queue.jobs and
                    win.queue.jobs[0].status == JobStatus.DONE, timeout=20000)
    # 상태 DONE 직후 시그널 전달과 경합하므로 결과(뷰어 로드)를 기다린다
    qtbot.waitUntil(lambda: "MR" in win.view_ab.track_names(),
                    timeout=10000)
    assert "vocals" in win.view_stems.track_names(), "완료 시 스템 뷰어에 스템 로드"
    assert set(win.player_stems._tracks) == set(STEMS_6)


def test_ab_player_wired(qtbot) -> None:
    """FR-05-1: position_changed → 파형 헤드 연결 + 탭 0 재생 컨트롤."""
    from PySide6.QtWidgets import QPushButton

    win = MainWindow(device=CPU, infer=_good_separation)
    qtbot.addWidget(win)
    win.player_ab.position_changed.emit(2.5)
    assert win.view_ab._position == 2.5, "A/B 플레이어 위치 → 파형 헤드 연결"
    win.player_stems.position_changed.emit(1.25)
    assert win.view_stems._position == 1.25, "스템 플레이어 위치 → 파형 헤드 연결"
    buttons = [b.text() for b in win.workspace.widget(0).findChildren(QPushButton)]
    assert "재생" in buttons and "일시정지" in buttons, "탭 0에 A/B 재생 컨트롤"


def test_job_info_metadata(qtbot, tmp_path: Path) -> None:
    """FR-02-2: 대기열 항목에 메타데이터(48kHz 등)가 표시된다."""
    src = tmp_path / "in48.wav"
    _make_src_wav(src, sr=48000)
    win = MainWindow(device=CPU, infer=_good_separation)
    qtbot.addWidget(win)
    win.add_files([src])
    assert "48000" in win.queue.jobs[0].info


def test_queue_context_actions(qtbot, tmp_path: Path) -> None:
    """FR-02-3: 취소/재시도/우선순위 이동이 UI 패널에서 가능해야 한다."""
    win = MainWindow(device=CPU, infer=_good_separation)
    qtbot.addWidget(win)
    for name in ("first", "second", "third"):
        win.add_files([tmp_path / f"{name}.wav"])
    panel = win.queue_panel
    panel.cancel_row(0)
    assert win.queue.jobs[0].status == JobStatus.CANCELLED
    panel.retry_row(0)
    assert win.queue.jobs[0].status == JobStatus.QUEUED
    panel.move_row(2, -1)
    assert [j.source.stem for j in win.queue.jobs] == ["first", "third", "second"]


def test_gpu_index_selection(qtbot) -> None:
    """FR-01-2: GPU 인덱스 콤보 선택이 chosen_device에 반영된다."""
    devices = [Device("dml", 0, "GPU0 (DirectML)"), Device("dml", 1, "GPU1 (DirectML)"),
               Device("cpu", -1, "CPU")]
    dlg = SettingsDialog(devices)
    qtbot.addWidget(dlg)
    dlg.select_backend("dml")
    dlg.select_gpu(1)
    assert dlg.chosen_device().index == 1, "내장/외장 GPU 선택 반영"

def test_queue_list_wraps_long_rows(qtbot) -> None:
    """긴 작업 행(파일명+메타+진행률)이 줄바꿈되어 진행률이 화면 안에 보인다."""
    from PySide6.QtCore import Qt

    from studiostem.pipeline.queue import BatchQueue
    from studiostem.ui.queue_panel import QueuePanel

    panel = QueuePanel(BatchQueue(device=CPU))
    qtbot.addWidget(panel)
    assert panel._list.wordWrap(), "행 줄바꿈 — 가로 스크롤로 진행률이 잘리지 않게"
    assert panel._list.horizontalScrollBarPolicy() == \
        Qt.ScrollBarPolicy.ScrollBarAlwaysOff

# ── 보컬 잔류 비율 슬라이더 (2026-11-28-vocal-ratio Task 2) ───────────────────

def test_workspace_vocal_ratio_sync(qtbot) -> None:
    ws = Workspace()
    qtbot.addWidget(ws)
    assert ws.vocal_ratio() == 0.0, "기본 0%(현행 동작)"
    ws._ratio_sliders[0].setValue(20)
    assert ws.vocal_ratio() == pytest.approx(0.2)
    assert ws._ratio_sliders[1].value() == 20, "두 탭 단일 소스 동기화"


def test_job_carries_vocal_ratio_from_ui(qtbot, tmp_path: Path) -> None:
    import wave as _wave
    src = tmp_path / "in.wav"
    with _wave.open(str(src), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(44100)
        wf.writeframes(b"\x00\x00" * 44100)
    win = MainWindow(device=CPU)
    qtbot.addWidget(win)
    win.workspace._ratio_sliders[0].setValue(30)
    win.add_files([src])
    assert win.queue.jobs[0].vocal_ratio == pytest.approx(0.3)

# ── 보컬 비율 리뷰 수정 (I-1 A/B 접미 MR, I-2 뷰어 페이지 슬라이더) ─────────────

def test_ab_viewer_loads_suffixed_mr(qtbot, tmp_path: Path) -> None:
    """비율 접미 MR(_MR_v20)도 A/B 뷰어에 로드된다(리뷰 I-1 회귀)."""
    import wave as _wave
    src = tmp_path / "song.wav"
    with _wave.open(str(src), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(44100)
        wf.writeframes(b"\x00\x00" * 44100)
    win = MainWindow(device=CPU)
    qtbot.addWidget(win)
    from studiostem.audio.io import AudioBuffer
    from studiostem.pipeline.job import Job
    from studiostem.pipeline.queue import process_job
    t = np.arange(4410) / 44100
    x = (0.3 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    z = AudioBuffer(np.stack([x, x]), 44100)
    job = Job(source=src, mode="2stem", exclude={"vocals"},
              output_dir=tmp_path / "out", formats=("wav",), vocal_ratio=0.2)
    process_job(job, CPU, cancel=lambda: False,
                infer=lambda buf, mode, device: {"vocals": z, "instrumental": z})
    win.queue.add(job)
    win._on_job_updated(0)
    assert "MR" in win.player_ab._tracks, "_MR_v20 접미 MR도 A/B에 로드"


def test_ratio_slider_on_center_pages(qtbot) -> None:
    """실앱 중앙 뷰어 페이지에서도 보컬 잔류 슬라이더가 보인다(리뷰 I-2)."""
    win = MainWindow(device=CPU)
    qtbot.addWidget(win)
    win.show()
    sliders = win.workspace._ratio_sliders
    assert len(sliders) >= 4, "탭 2 + 뷰어 페이지 2 = 최소 4개"
    win.workspace.setCurrentIndex(0)
    assert sliders[2].isVisible(), "A/B 페이지 슬라이더 노출"
    win.workspace.setCurrentIndex(1)
    assert sliders[3].isVisible(), "스텝 페이지 슬라이더 노출"

# ── 대기열 제거 UI (2026-11-28-queue-remove Task 2) ───────────────────────────

def test_delete_key_removes_selected_row(qtbot, tmp_path: Path) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from studiostem.pipeline.job import Job
    from studiostem.pipeline.queue import BatchQueue
    from studiostem.ui.queue_panel import QueuePanel

    q = BatchQueue(device=CPU)
    panel = QueuePanel(q)
    qtbot.addWidget(panel)
    panel.show()
    q.add(Job(source=tmp_path / "a.wav", mode="2stem", exclude=set(),
              output_dir=tmp_path, formats=("wav",)))
    panel._list.setCurrentIndex(panel._list.model().index(0, 0))
    panel.activateWindow()
    panel._list.setFocus()
    qtbot.waitUntil(lambda: QApplication.instance().focusWidget() is panel._list,
                    timeout=2000)
    qtbot.keyClick(panel._list.viewport(), Qt.Key.Key_Delete)
    assert not q.jobs, "Delete 키로 선택 행 제거"


def test_remove_row_refuses_running(qtbot, tmp_path: Path) -> None:
    from studiostem.pipeline.job import Job, JobStatus
    from studiostem.pipeline.queue import BatchQueue
    from studiostem.ui.queue_panel import QueuePanel

    q = BatchQueue(device=CPU)
    panel = QueuePanel(q)
    qtbot.addWidget(panel)
    q.add(Job(source=tmp_path / "a.wav", mode="2stem", exclude=set(),
              output_dir=tmp_path, formats=("wav",)))
    q.jobs[0].status = JobStatus.RUNNING
    panel._remove_row(0)
    assert len(q.jobs) == 1, "RUNNING 제거 거부"

def test_queue_row_shows_stage(qtbot, tmp_path: Path) -> None:
    from studiostem.pipeline.job import Job, JobStatus
    from studiostem.pipeline.queue import BatchQueue
    from studiostem.ui.queue_panel import QueueModel, QueuePanel
    q = BatchQueue(device=CPU)
    panel = QueuePanel(q)
    qtbot.addWidget(panel)
    job = Job(source=tmp_path / "a.wav", mode="2stem", exclude=set(),
              output_dir=tmp_path, formats=("wav",))
    job.status = JobStatus.RUNNING
    job.stage = "분리"
    job.progress = 0.4
    q.add(job)
    model = panel._list.model()
    text = model.data(model.index(0, 0))
    assert "분리" in text and "40%" in text, "행에 단계+진행률"

# ── 작업 상세 패널 (2026-11-28-job-stage-status Task 2) ───────────────────────

def test_detail_panel_shows_selected_job(qtbot, tmp_path: Path) -> None:
    from studiostem.pipeline.job import Job, JobStatus
    from studiostem.pipeline.queue import BatchQueue
    from studiostem.ui.queue_panel import QueuePanel
    q = BatchQueue(device=CPU)
    panel = QueuePanel(q)
    qtbot.addWidget(panel)
    panel.show()
    src = tmp_path / "a.wav"
    job = Job(source=src, mode="2stem", exclude=set(), output_dir=tmp_path,
              formats=("wav",))
    job.status = JobStatus.DONE
    out = tmp_path / "a_MR.wav"
    out.write_bytes(b"x")
    job.outputs = (out,)
    q.add(job)
    panel._list.setCurrentIndex(panel._list.model().index(0, 0))
    qtbot.waitUntil(lambda: "a.wav" in panel._detail_file.text(), timeout=2000)
    assert "a_MR.wav ✓" in panel._detail_outputs.text(), "산출물+존재 표시"


def test_detail_panel_survives_removed_selection(qtbot, tmp_path: Path) -> None:
    from studiostem.pipeline.job import Job
    from studiostem.pipeline.queue import BatchQueue
    from studiostem.ui.queue_panel import QueuePanel
    q = BatchQueue(device=CPU)
    panel = QueuePanel(q)
    qtbot.addWidget(panel)
    job = Job(source=tmp_path / "b.wav", mode="2stem", exclude=set(),
              output_dir=tmp_path, formats=("wav",))
    q.add(job)
    panel._list.setCurrentIndex(panel._list.model().index(0, 0))
    q.remove(0)
    panel._touch_detail(-1)  # 제거 후 emit(-1)이 와도 크래시 없이 무시

def test_detail_panel_follows_selection_not_updates(qtbot, tmp_path: Path) -> None:
    """선택한 작업이 화면에 유지되고, 다른 작업의 갱신이 패널을 강탈하지 않는다(리뷰 I-1)."""
    from studiostem.pipeline.job import Job, JobStatus
    from studiostem.pipeline.queue import BatchQueue
    from studiostem.ui.queue_panel import QueuePanel
    q = BatchQueue(device=CPU)
    panel = QueuePanel(q)
    qtbot.addWidget(panel)
    panel.show()
    a = Job(source=tmp_path / "a.wav", mode="2stem", exclude=set(),
            output_dir=tmp_path, formats=("wav",))
    a.status = JobStatus.RUNNING
    a.stage = "분리"
    a.progress = 0.4
    b = Job(source=tmp_path / "b.wav", mode="2stem", exclude=set(),
            output_dir=tmp_path, formats=("wav",))
    b.status = JobStatus.DONE
    q.add(a)
    q.add(b)
    panel._list.setCurrentIndex(panel._list.model().index(1, 0))  # B 선택
    q.job_updated.emit(0)  # A의 진행 emit — 패널이 A로 전환되면 안 됨
    assert "b.wav" in panel._detail_file.text(), "선택 작업 유지"

# ── 중앙 탭 진행 스트립 (사용자 요청: 빠른생성/스템/MIDI 칸에서 진행 표시) ─────

def test_center_progress_on_three_pages(qtbot) -> None:
    win = MainWindow(device=CPU)
    qtbot.addWidget(win)
    assert len(win._center_progress) == 3, "빠른생성/스템/MIDI 탭 3곳"


def test_center_progress_tracks_current_job(qtbot, tmp_path: Path) -> None:
    from studiostem.pipeline.job import Job, JobStatus
    from studiostem.pipeline.queue import BatchQueue
    win = MainWindow(device=CPU)
    qtbot.addWidget(win)
    job = Job(source=tmp_path / "a.wav", mode="2stem", exclude=set(),
              output_dir=tmp_path, formats=("wav",))
    win.queue.add(job)
    win._update_center_progress()  # 대기 — 숨김 또는 0%
    strip = win._center_progress[0]
    assert strip._bar.value() == 0
    job.status = JobStatus.RUNNING
    job.stage = "분리"
    job.progress = 0.4
    win._update_center_progress()
    assert strip._bar.value() == 40, "중앙 탭에서 진행률 상승"
    assert "분리" in strip._label.text() and "a.wav" in strip._label.text()
    job.status = JobStatus.DONE
    job.progress = 1.0
    win._update_center_progress()
    assert strip._bar.value() == 100 and "완료" in strip._label.text()

# ── 명시적 모드 선택기 (2026-12-02-explicit-mode-selector Task 1) ─────────────

def test_export_bar_mode_selector(qtbot) -> None:
    bar = ExportBar()
    qtbot.addWidget(bar)
    assert bar.mode() == "2stem", "기본 2스텝"
    bar.set_mode("6stem")
    assert bar.mode() == "6stem"


def test_add_files_uses_bar_mode_not_tab(qtbot, tmp_path: Path) -> None:
    win = MainWindow(device=CPU)
    qtbot.addWidget(win)
    win.export_bar.set_mode("6stem")
    win.workspace.setCurrentIndex(0)  # 빠른 생성 탭 — 모드와 무관해야 함
    win.add_files([tmp_path / "a.wav"])
    assert win.queue.jobs[0].mode == "6stem", "탭이 아닌 바 모드"
    win.export_bar.set_mode("2stem")
    win.add_files([tmp_path / "b.wav"])
    assert win.queue.jobs[1].mode == "2stem"


def test_add_files_respects_exclude_gate(qtbot, tmp_path: Path) -> None:
    win = MainWindow(device=CPU)
    qtbot.addWidget(win)
    win.export_bar.set_mode("6stem")
    win.add_files([tmp_path / "a.wav"])
    assert win.queue.jobs[0].exclude == {"vocals", "guitar"}, "6스텝은 탭 체크박스 값"
    win.export_bar.set_mode("2stem")
    win.add_files([tmp_path / "b.wav"])
    assert win.queue.jobs[1].exclude == {"vocals"}, "2스텝은 vocals 제외 고정"

def test_mode_guidance_order_and_tooltip(qtbot) -> None:
    """안내 순서 = 스냅샷 순서(리뷰 I-1): 모드를 '고른 뒤' 추가하도안 안내, 툴팁도 추가 시점 명시."""
    from PySide6.QtWidgets import QLabel

    win = MainWindow(device=CPU)
    qtbot.addWidget(win)
    texts = " ".join(l.text() for l in win.workspace.findChildren(QLabel))
    assert "고른 뒤" in texts and "추가" in texts, "선택 먼저 안내"
    assert texts.index("고른 뒤") < texts.index("추가"), "선택이 추가보다 앞"
    assert "대기열에 추가하는 시점" in win.export_bar._mode.toolTip(), "툴팁에 적용 시점 명시"
    assert "2스템" not in texts, "스텝 오탈자 없음(스템 통일)"
