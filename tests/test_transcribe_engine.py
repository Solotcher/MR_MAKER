"""transcribe.engine 계약 테스트 (FR-04-1/2). 실모델 소형 입력 — 1회 실행 ~30초 허용."""
from __future__ import annotations

import numpy as np
from pretty_midi import PrettyMIDI

from studiostem.audio.io import AudioBuffer
from studiostem.transcribe.engine import transcribe_stems

SR = 44100


def _tone(n: int = SR // 2, freq: float = 440.0, amp: float = 0.4) -> AudioBuffer:
    t = np.arange(n) / SR
    x = amp * np.sin(2 * np.pi * freq * t)
    return AudioBuffer(np.stack([x, x]).astype(np.float32), SR)


def _silent() -> AudioBuffer:
    return AudioBuffer(np.zeros((2, SR // 2), np.float32), SR)


def test_transcribe_three_stems() -> None:
    stems = {"vocals": _tone(), "drums": _tone(amp=0.5), "bass": _tone(freq=110.0)}
    vals: list[float] = []
    result = transcribe_stems(stems, on_progress=vals.append)
    assert set(result.stems) == {"vocals", "drums", "bass"}
    assert all(isinstance(pm, PrettyMIDI) for pm in result.stems.values())
    assert len(result.beats) > 0
    assert 60.0 <= result.bpm <= 200.0
    assert vals and vals[-1] == 1.0
    vocal_notes = [n for i in result.stems["vocals"].instruments for n in i.notes]
    assert len(vocal_notes) > 0, "440Hz 사인에서 노트 검출"


def test_drums_marked_as_drum() -> None:
    stems = {"drums": _tone(amp=0.5)}
    result = transcribe_stems(stems)
    insts = result.stems["drums"].instruments
    assert insts, "드럼 전사 결과 존재"
    assert any(i.is_drum for i in insts), "ADTOF 결과는 GM 드럼 채널"


def test_silent_stem_no_crash() -> None:
    stems = {"vocals": _tone(), "drums": _silent()}
    result = transcribe_stems(stems)
    assert isinstance(result.stems["drums"], PrettyMIDI), "무음 스템도 크래시 없이 반환"


def test_silent_drums_beat_fallback() -> None:
    stems = {"drums": _silent(), "vocals": _tone(), "bass": _tone(freq=110.0)}
    result = transcribe_stems(stems)
    assert len(result.beats) > 0, "드럼 무음 → 가청 스템에서 비트 검출"
    assert 60.0 <= result.bpm <= 200.0


def test_quantize_applied() -> None:
    stems = {"vocals": _tone()}
    result = transcribe_stems(stems, quantize="16th")
    step = 60.0 / result.bpm * 0.25
    for inst in result.stems["vocals"].instruments:
        for n in inst.notes:
            assert abs(n.start / step - round(n.start / step)) < 1e-3, "16th 그리드 정렬"
