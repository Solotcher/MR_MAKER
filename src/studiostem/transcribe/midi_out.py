"""MIDI/MusicXML 산출물 작성 (FR-04-3).

큐베이스 이관 관점 속성을 보장한다: 통합 MIDI는 Type-1, 트랙명=스템명,
템포 트랙에 검출 BPM, 드럼은 채널 10(is_drum)·GM 표준, 악기 프로그램은
스템별 GM 번호를 부여해 Cubase 트랙 인스펙터에서 즉시 구분 가능하게 한다.
"""
from __future__ import annotations

import struct
from pathlib import Path

from pretty_midi import Instrument, PrettyMIDI

from studiostem.pipeline.naming import build_output_name
from studiostem.transcribe.engine import TranscriptionResult

# 스템 → GM 프로그램 번호(0 기반): bass=33(Electric Bass), piano=0, guitar=27,
# vocals=53(Voice Oohs), other=49(Strings Ensemble)
_STEM_PROGRAMS = {"bass": 33, "piano": 0, "guitar": 27,
                  "vocals": 53, "other": 49, "instrumental": 0}


def write_midi_files(result: TranscriptionResult, source: Path,
                     out_dir: Path) -> tuple[Path, ...]:
    """트랙별 .mid + 통합 멀티트랙 .mid(Type-1, 템포 트랙 포함)를 작성한다."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []

    for name, pm in result.stems.items():
        p = out_dir / f"{build_output_name(source, name)}.mid"
        pm.write(str(p))
        paths.append(p)

    combined = PrettyMIDI(initial_tempo=result.bpm)
    for name, pm in result.stems.items():
        for inst in pm.instruments:
            ni = Instrument(program=_STEM_PROGRAMS.get(name, inst.program),
                            is_drum=inst.is_drum or name == "drums", name=name)
            ni.notes = list(inst.notes)
            ni.pitch_bends = list(inst.pitch_bends)
            combined.instruments.append(ni)
    combined_path = out_dir / f"{source.stem}_MIDI.mid"
    combined.write(str(combined_path))
    paths.append(combined_path)
    return tuple(paths)


def load_combined(path: Path) -> dict:
    """큐베이스 관점 검증용: 통합 MIDI의 템포/트랙 속성을 되읽는다."""
    pm = PrettyMIDI(str(path))
    with open(path, "rb") as f:
        header = f.read(14)
    fmt, _ntracks = struct.unpack(">HH", header[8:12])
    tempos = pm.get_tempo_changes()
    bpm = float(tempos[1][0]) if len(tempos[1]) else 120.0
    tracks = {inst.name: {"is_drum": inst.is_drum, "program": inst.program,
                          "notes": len(inst.notes)}
              for inst in pm.instruments}
    return {"type1": fmt == 1, "bpm": bpm, "tracks": tracks}


def write_musicxml(result: TranscriptionResult, source: Path,
                   out_dir: Path) -> Path | None:
    """통합 MIDI를 MusicXML로 변환한다. 실패 시 None(작업 중단 아님)."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{source.stem}_score.musicxml"
    try:
        from music21 import converter
        tmp_mid = out_dir / f"{source.stem}_MIDI.mid"
        if not tmp_mid.exists():
            write_midi_files(result, source, out_dir)
        score = converter.parse(str(tmp_mid))
        score.write("musicxml", fp=str(out_path))
        return out_path
    except Exception:  # noqa: BLE001 — 악보 변환 실패는 MIDI 산출을 막지 않는다
        return None
