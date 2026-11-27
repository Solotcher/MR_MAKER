"""파형 뷰어 + 멀티트랙 A/B 플레이어 (FR-05-1).

끊김 없는 솔로/뮤트: 트랙별 QAudioSink를 동시 재생 상태로 두고 mute는
setMuted 전환만으로 처리한다(재생 스트림을 끊지 않는다).
"""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import QObject, QRectF, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtMultimedia import QAudioFormat, QAudioSink, QMediaDevices, QtAudio
from PySide6.QtWidgets import QWidget

from studiostem.audio.io import AudioBuffer

_LANE_COLORS = ["#5b8def", "#e07a5f", "#81c784", "#ba68c8", "#ffd54f", "#4dd0e1"]


def waveform_peaks(samples: np.ndarray, width_px: int) -> np.ndarray:
    """트랙 파형의 픽셀별 min/max 피크. 반환 shape (width_px, 2)."""
    mono = samples.mean(axis=0) if samples.ndim == 2 else samples
    n = int(mono.shape[0])
    if n == 0 or width_px <= 0:
        return np.zeros((max(width_px, 0), 2), dtype=np.float32)
    edges = np.linspace(0, n, width_px + 1).astype(int)
    peaks = np.zeros((width_px, 2), dtype=np.float32)
    for i in range(width_px):
        seg = mono[edges[i]:edges[i + 1]]
        if seg.size:
            peaks[i, 0] = seg.min()
            peaks[i, 1] = seg.max()
    return peaks


class WaveformView(QWidget):
    """트랙별 레인 파형 + 재생 헤드."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._lanes: dict[str, np.ndarray] = {}
        self._order: list[str] = []
        self._position = 0.0  # 초
        self._duration = 0.0  # 초
        self.setMinimumHeight(120)

    def track_names(self) -> list[str]:
        return list(self._order)

    def set_track(self, name: str, buf: AudioBuffer) -> None:
        width = max(self.width(), 200)
        self._lanes[name] = waveform_peaks(buf.samples, width)
        if name not in self._order:
            self._order.append(name)
        self._duration = max(self._duration,
                             buf.samples.shape[1] / buf.sample_rate)
        self.update()

    def set_position(self, sec: float) -> None:
        self._position = float(sec)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        w, h = self.width(), self.height()
        painter.fillRect(0, 0, w, h, QColor("#1e1e24"))
        if not self._order:
            return
        lane_h = h / len(self._order)
        for i, name in enumerate(self._order):
            peaks = self._lanes[name]
            top = int(i * lane_h)
            color = QColor(_LANE_COLORS[i % len(_LANE_COLORS)])
            painter.setPen(color)
            painter.setBrush(color)
            n = peaks.shape[0]
            if n and self._duration > 0:
                px_w = w / n
                for x in range(n):
                    lo = top + lane_h / 2 * (1.0 - peaks[x, 1])
                    hi = top + lane_h / 2 * (1.0 - peaks[x, 0])
                    painter.drawRect(QRectF(x * px_w, lo, max(px_w, 0.8),
                                            max(hi - lo, 0.8)))
            painter.setPen(QColor("#cccccc"))
            painter.drawText(6, top + 14, name)
        if self._duration > 0:
            x = int(self._position / self._duration * w)
            painter.setPen(QColor("#ffffff"))
            painter.drawLine(x, 0, x, h)


class Player(QObject):
    """트랙 동시 재생 + 즉시 뮤트/솔로 전환."""

    position_changed = Signal(float)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._tracks: dict[str, AudioBuffer] = {}
        self._sinks: dict[str, QAudioSink] = {}
        self._io: dict[str, object] = {}  # push 모드 QIODevice (sink.start() 반환)
        self._muted: set[str] = set()
        self._offset: dict[str, int] = {}
        self._pcm: dict[str, bytes] = {}
        self._sr = 44100
        self._ch = 2
        self._feed = QTimer(self)
        self._feed.setInterval(50)
        self._feed.timeout.connect(self._push_buffers)
        self._pos_timer = QTimer(self)
        self._pos_timer.setInterval(100)
        self._pos_timer.timeout.connect(self._emit_position)

    def load(self, tracks: dict[str, AudioBuffer]) -> None:
        self.stop()
        self._tracks = dict(tracks)
        self._sinks.clear()
        self._offset.clear()
        if tracks:
            first = next(iter(tracks.values()))
            self._sr = first.sample_rate
            self._ch = first.samples.shape[0]

    def _ensure_sinks(self) -> None:
        if self._sinks:
            return
        output = QMediaDevices.defaultAudioOutput()
        fmt = QAudioFormat()
        fmt.setSampleRate(self._sr)
        fmt.setChannelCount(self._ch)
        fmt.setSampleFormat(QAudioFormat.SampleFormat.Float)
        for name, buf in self._tracks.items():
            self._pcm[name] = np.ascontiguousarray(buf.samples.T, dtype="<f4").tobytes()
            sink = QAudioSink(output, fmt, self)
            sink.setVolume(0.0 if name in self._muted else 1.0)
            self._sinks[name] = sink
            self._offset[name] = 0

    def play(self) -> None:
        self._ensure_sinks()
        for name, sink in self._sinks.items():
            if sink.state() != QtAudio.State.ActiveState:
                self._io[name] = sink.start()  # push 모드 QIODevice
        self._feed.start()
        self._pos_timer.start()

    def pause(self) -> None:
        for sink in self._sinks.values():
            sink.suspend()
        self._feed.stop()

    def stop(self) -> None:
        for sink in self._sinks.values():
            sink.stop()
        self._io.clear()
        self._feed.stop()
        self._pos_timer.stop()

    def seek(self, sec: float) -> None:
        sec = max(0.0, min(sec, self._duration() or 0.0))
        if self._sinks:
            frame = int(sec * self._sr) * self._ch * 4  # float32 인터리브 프레임
            for name, sink in self._sinks.items():
                sink.stop()
                self._offset[name] = frame
                self._io[name] = sink.start()
            self._push_buffers()
        self.position_changed.emit(sec)
        self._pos_timer.start()

    def set_mute(self, track: str, muted: bool) -> None:
        if muted:
            self._muted.add(track)
        else:
            self._muted.discard(track)
        sink = self._sinks.get(track)
        if sink is not None:
            sink.setVolume(0.0 if muted else 1.0)  # 재생 흐름 유지 — 끊김 없음(FR-05-1)

    def solo(self, track: str) -> None:
        for name in self._tracks:
            self.set_mute(name, name != track)

    def _duration(self) -> float:
        if not self._tracks:
            return 0.0
        buf = next(iter(self._tracks.values()))
        return buf.samples.shape[1] / buf.sample_rate

    def _push_buffers(self) -> None:
        for name, sink in self._sinks.items():
            io = self._io.get(name)
            data = self._pcm.get(name, b"")
            off = self._offset.get(name, 0)
            if io is None or off >= len(data):
                continue
            free = sink.bytesFree()
            if free <= 0:
                continue
            chunk = data[off:off + min(65536, free)]
            written = io.write(chunk)
            self._offset[name] = off + written

    def _emit_position(self) -> None:
        sinks = [s for s in self._sinks.values() if s is not None]
        if not sinks:
            return
        sec = sinks[0].processedUSecs() / 1_000_000.0
        self.position_changed.emit(sec)
