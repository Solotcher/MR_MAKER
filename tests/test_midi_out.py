"""transcribe.midi_out 계약 테스트 (FR-04-3, 큐베이스 이관 관점)."""
from __future__ import annotations

import struct
from pathlib import Path

import numpy as np
from pretty_midi import Instrument, Note, PrettyMIDI

from studiostem.transcribe.engine import TranscriptionResult
from studiostem.transcribe.midi_out import load_combined, write_midi_files, write_musicxml


def _result() -> TranscriptionResult:
    vocals = PrettyMIDI(initial_tempo=120)
    v = Instrument(program=53, name="vocals")
    v.notes.append(Note(velocity=100, pitch=72, start=0.0, end=0.5))
    vocals.instruments.append(v)

    drums = PrettyMIDI(initial_tempo=120)
    d = Instrument(program=0, is_drum=True, name="drums")
    d.notes.append(Note(velocity=110, pitch=36, start=0.0, end=0.1))
    d.notes.append(Note(velocity=110, pitch=38, start=0.5, end=0.6))
    drums.instruments.append(d)

    return TranscriptionResult(
        stems={"vocals": vocals, "drums": drums},
        bpm=123.4,
        beats=np.array([0.0, 0.486, 0.973]),
        downbeats=np.array([0.0]),
    )


def test_write_midi_files(tmp_path: Path) -> None:
    outputs = write_midi_files(_result(), Path("노래방 마스터.wav"), tmp_path)
    names = {p.name for p in outputs}
    assert {"노래방 마스터_vocals.mid", "노래방 마스터_drums.mid",
            "노래방 마스터_MIDI.mid"} <= names
    assert all(p.exists() for p in outputs)


def test_combined_cubase_properties(tmp_path: Path) -> None:
    outputs = write_midi_files(_result(), Path("노래방 마스터.wav"), tmp_path)
    combined = next(p for p in outputs if p.name.endswith("_MIDI.mid"))
    # Type-1 확인(멀티트랙): 헤더 format 필드
    with open(combined, "rb") as f:
        header = f.read(14)
    fmt, ntracks = struct.unpack(">HH", header[8:12])
    assert fmt == 1, "통합 MIDI는 Type-1"
    assert ntracks >= 3, "템포 포함 트랙 수"
    loaded = load_combined(combined)
    assert abs(loaded["bpm"] - 123.4) < 0.5, "검출 BPM이 템포 트랙에 기록됨"
    assert loaded["tracks"]["drums"]["is_drum"] is True, "드럼 채널 10 지정"
    assert loaded["tracks"]["vocals"]["is_drum"] is False
    assert loaded["tracks"]["vocals"]["program"] == 53
    assert loaded["tracks"]["drums"]["notes"] == 2


def test_write_musicxml(tmp_path: Path) -> None:
    out = write_musicxml(_result(), Path("노래방 마스터.wav"), tmp_path)
    assert out is not None and out.exists() and out.suffix == ".musicxml"
    assert out.stat().st_size > 200
