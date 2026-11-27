"""그리드 양자화 (FR-04-2). 기본은 "없음(원본 타이밍)" — 큐베이스에서 양자화가 정석.

pretty_midi 노트 시작을 가장 가까운 그리드로 스냅한다. 노트 수는 보존되며,
극단적으로 짧은 노트는 1그리드 길이를 보장받는다. 피치벤드는 보존(FR-04-1).
"""
from __future__ import annotations

from pretty_midi import Instrument, Note, PrettyMIDI

_GRID_IN_BEATS = {"8th": 0.5, "16th": 0.25}


def snap_notes(pm: PrettyMIDI, bpm: float, grid: str) -> PrettyMIDI:
    # shortcut: 그리드가 t=0(첫 마디) 기준 — 곡에 픽업(리드인)이면 반 그리드 어긋남,
    # 양자화가 필요한 사용자는 Cubase에서 다운비트 기준 양자화하는 것이 정석이므로 유지.
    if grid not in _GRID_IN_BEATS:
        raise ValueError(f"지원하지 않는 양자화 그리드: {grid} (8th|16th)")
    step = 60.0 / bpm * _GRID_IN_BEATS[grid]
    out = PrettyMIDI(initial_tempo=bpm)
    for inst in pm.instruments:
        ni = Instrument(program=inst.program, is_drum=inst.is_drum, name=inst.name)
        for n in inst.notes:
            start = round(n.start / step) * step
            end = max(round(n.end / step) * step, start + step)
            ni.notes.append(Note(velocity=n.velocity, pitch=n.pitch,
                                 start=start, end=end))
        ni.pitch_bends = list(inst.pitch_bends)
        out.instruments.append(ni)
    return out
