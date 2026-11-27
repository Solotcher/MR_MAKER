"""transcribe.quantize 계약 테스트 (FR-04-2 양자화)."""
from __future__ import annotations

import pytest
from pretty_midi import Instrument, Note, PrettyMIDI

from studiostem.transcribe.quantize import snap_notes


def _pm_with_note(start: float, end: float, pitch: int = 60,
                  is_drum: bool = False) -> PrettyMIDI:
    pm = PrettyMIDI(initial_tempo=120)
    inst = Instrument(program=0, is_drum=is_drum)
    inst.notes.append(Note(velocity=100, pitch=pitch, start=start, end=end))
    inst.pitch_bends.append(type("B", (), {"pitch_bend": 100, "start": 0.0, "end": 0.1})())
    pm.instruments.append(inst)
    return pm


def test_snap_16th() -> None:
    out = snap_notes(_pm_with_note(0.23, 0.4), 120.0, "16th")  # 16th = 0.125s
    n = out.instruments[0].notes[0]
    assert abs(n.start - 0.25) < 1e-6
    assert n.end > n.start, "duration 0 금지"
    assert len(out.instruments[0].notes) == 1, "노트 수 보존"


def test_snap_8th() -> None:
    out = snap_notes(_pm_with_note(0.3, 0.5), 120.0, "8th")  # 8th = 0.25s
    n = out.instruments[0].notes[0]
    assert abs(n.start - 0.25) < 1e-6


def test_snap_preserves_pitch_bends_and_drum() -> None:
    out = snap_notes(_pm_with_note(0.23, 0.4, is_drum=True), 120.0, "16th")
    inst = out.instruments[0]
    assert inst.is_drum is True
    assert len(inst.pitch_bends) == 1, "피치벤드 보존(FR-04-1)"


def test_snap_short_note_gets_one_grid() -> None:
    out = snap_notes(_pm_with_note(0.23, 0.24), 120.0, "16th")
    n = out.instruments[0].notes[0]
    assert abs(n.end - n.start - 0.125) < 1e-6, "극단적으로 짧은 노트는 1그리드 보장"


def test_invalid_grid_raises() -> None:
    with pytest.raises(ValueError):
        snap_notes(_pm_with_note(0.23, 0.4), 120.0, "1/4")
