"""Phase 2 스파이크 1: Basic Pitch ONNX 전사 실측 (TF 미설치 경량 구성).

합성 4분곡의 분리 스템(piano/vocals)을 전사해 소요 시간·노트 수·피치벤드를 확인한다.
220Hz 사인 → MIDI A3(57) 근처 노트가 나오면 정상 동작.
"""
import time
from pathlib import Path

from basic_pitch.inference import predict

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / ".tmp" / "transcribe_spike"
OUT.mkdir(parents=True, exist_ok=True)

for stem in ("piano", "vocals"):
    wav = ROOT / ".tmp" / "spike" / "6stem_cpu" / f"{stem}.wav"
    t0 = time.perf_counter()
    model_output, midi_data, note_events = predict(str(wav))
    dt = time.perf_counter() - t0
    notes = sorted((n.pitch, round(n.start, 2), round(n.end, 2))
                   for inst in midi_data.instruments for n in inst.notes)
    bends = sum(len(i.pitch_bends) for i in midi_data.instruments)
    pitches = sorted({p for p, _, _ in notes})
    print(f"[{stem}] {dt:.1f}s | notes={len(notes)} | pitches(MIDI)={pitches[:10]} | pitch_bends={bends}")
    midi_data.write(str(OUT / f"{stem}.mid"))
