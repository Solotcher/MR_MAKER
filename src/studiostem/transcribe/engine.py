"""전사 엔진 (FR-04-1/2): Basic Pitch(음정) + ADTOF(드럼) + beat-this(BPM/다운비트).

모든 추론은 CPU 전용(스파이크 실측: 4분곡 전 스템 합계 ~17초). 모델은 모듈 수준에서
1회 로드해 재사용한다. beat-this 체크포인트는 번들(assets/beat_this) 우선 —
없으면 개발 편의로 shortname("final0") 다운로드 후 on_notice로 통지한다.
"""
from __future__ import annotations

import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np
from pretty_midi import PrettyMIDI

from studiostem.audio.analyze import check_integrity
from studiostem.audio.io import AudioBuffer
from studiostem.transcribe.quantize import snap_notes

ProgressFn = Callable[[float], None]
NoticeFn = Callable[[str], None]

_BPM_MIN, _BPM_MAX = 60.0, 200.0
_PITCH_STEMS = ("vocals", "bass", "guitar", "piano", "instrumental", "other")

_MODEL: object | None = None            # basic-pitch Model
_F2B: object | None = None              # beat-this File2Beats


@dataclass(frozen=True)
class TranscriptionResult:
    stems: dict[str, PrettyMIDI]   # 스템명 → 노트 이벤트(드럼은 GM맵, is_drum=True)
    bpm: float
    beats: np.ndarray              # 초 단위 비트 시각
    downbeats: np.ndarray


def _beat_checkpoint() -> str:
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        bundled = base / "assets" / "beat_this" / "beat_this-final0.ckpt"
    else:
        bundled = Path(__file__).resolve().parents[3] / "assets" / "beat_this" / "beat_this-final0.ckpt"
    return str(bundled) if bundled.exists() else "final0"


def _get_pitch_model():
    """predict() 기본값이 내장 nmp.onnx를 가리키므로 별도 캐시 불필요(라이브러리 내부 캐시)."""
    return None


def _get_f2b(notice: NoticeFn | None):
    global _F2B
    if _F2B is None:
        from beat_this.inference import File2Beats
        ckpt = _beat_checkpoint()
        if _F2B is None and not Path(ckpt).exists() and notice:
            notice("beat-this 체크포인트 번들이 없어 다운로드합니다(개발 환경)")
        _F2B = File2Beats(checkpoint_path=ckpt, device="cpu")
    return _F2B


def _is_silent(buf: AudioBuffer) -> bool:
    return check_integrity(buf).is_silent


def transcribe_stems(stems: dict[str, AudioBuffer], quantize: str = "none",
                     device: str = "cpu", on_progress: ProgressFn | None = None,
                     on_notice: NoticeFn | None = None) -> TranscriptionResult:
    """스템들을 MIDI 노트 이벤트로 전사한다(FR-04-1).

    drums는 ADTOF(GM 드럼맵, is_drum=True), 나머지는 Basic Pitch.
    거의 무음 스템은 크래시 대신 빈 PrettyMIDI를 반환한다.
    """
    if device != "cpu":
        raise ValueError("전사는 CPU 전용입니다(device='cpu'만 지원)")

    # 1) BPM/비트: instrumental > drums > 첫 스템 순으로, 소리 있는 스템을 선택
    beat_src = next((stems[k] for k in ("instrumental", "drums", *stems)
                     if k in stems and not _is_silent(stems[k])), None)
    f2b = _get_f2b(on_notice)
    beats = np.array([], dtype=np.float64)
    downbeats = np.array([], dtype=np.float64)
    bpm = 120.0
    if beat_src is None:
        if on_notice:
            on_notice("소리 있는 비트 소스가 없어 템포를 120으로 설정합니다")
    else:
        with tempfile.TemporaryDirectory(prefix="studiostem_tr_") as td:
            src = Path(td) / "beat_src.wav"
            _write_wav(src, beat_src)
            beats, downbeats = f2b(str(src))
        est = 60.0 / float(np.median(np.diff(beats))) if len(beats) >= 4 else 0.0
        while est > _BPM_MAX:  # 옥타브 폴딩: 280→140처럼 2배/절반 오차를 줄인다
            est /= 2
        while 0 < est < _BPM_MIN:
            est *= 2
        if _BPM_MIN <= est <= _BPM_MAX:
            bpm = round(est, 1)
        elif on_notice:
            on_notice("비트 검출 실패 — 템포 120으로 대체합니다")
    if on_progress:
        on_progress(0.1)

    # 2) 스템별 전사
    result_stems: dict[str, PrettyMIDI] = {}
    names = list(stems.keys())
    for idx, name in enumerate(names):
        buf = stems[name]
        if _is_silent(buf):
            result_stems[name] = PrettyMIDI(initial_tempo=bpm)
        elif name == "drums":
            result_stems[name] = _transcribe_drums(buf, bpm)
        else:
            result_stems[name] = _transcribe_pitch(buf, bpm)
        if on_progress:
            on_progress(0.1 + 0.9 * (idx + 1) / len(names))

    # 3) 양자화(FR-04-2, 기본 none)
    if quantize != "none":
        result_stems = {k: snap_notes(pm, bpm, quantize)
                        for k, pm in result_stems.items()}
    return TranscriptionResult(stems=result_stems, bpm=bpm,
                               beats=beats, downbeats=downbeats)


def _write_wav(path: Path, buf: AudioBuffer) -> None:
    import soundfile as sf
    sf.write(str(path), buf.samples.T, buf.sample_rate, subtype="PCM_16")


def _transcribe_pitch(buf: AudioBuffer, bpm: float) -> PrettyMIDI:
    from basic_pitch.inference import predict
    with tempfile.TemporaryDirectory(prefix="studiostem_tr_") as td:
        wav = Path(td) / "in.wav"
        _write_wav(wav, buf)
        _, midi_data, _ = predict(str(wav))
    return _retimed(midi_data, bpm)


def _transcribe_drums(buf: AudioBuffer, bpm: float) -> PrettyMIDI:
    from adtof_pytorch import transcribe_to_midi
    with tempfile.TemporaryDirectory(prefix="studiostem_tr_") as td:
        wav = Path(td) / "in.wav"
        midi_out = Path(td) / "out.mid"
        _write_wav(wav, buf)
        transcribe_to_midi(str(wav), str(midi_out), device="cpu")
        pm = PrettyMIDI(str(midi_out))
    return _retimed(pm, bpm)


def _retimed(pm: PrettyMIDI, bpm: float) -> PrettyMIDI:
    """스템 MIDI의 템포를 검출 BPM으로 통일한다(산출물 템포 트랙 일관성)."""
    out = PrettyMIDI(initial_tempo=bpm)
    for inst in pm.instruments:
        ni = type(inst)(program=inst.program, is_drum=inst.is_drum, name=inst.name)
        ni.notes = list(inst.notes)
        ni.pitch_bends = list(inst.pitch_bends)
        out.instruments.append(ni)
    return out
