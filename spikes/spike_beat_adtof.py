"""Phase 2 스파이크 2: beat-this(BPM/다운비트) + ADTOF(드럼 전사) 실측.

1) 120BPM 클릭 트랙(정답 120) 생성 → beat-this가 BPM≈120, 다운비트를 잡는지 확인
2) 합성 4분 믹스에서 파일2Beats 속도 실측
3) ADTOF-pytorch API 확인 후 드럼 스템 전사 실행(속도·GM 드럼맵 매핑 확인)
"""
import time
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
TMP = ROOT / ".tmp" / "transcribe_spike"
TMP.mkdir(parents=True, exist_ok=True)
SR = 44100


def make_click_track(path: Path, bpm: float = 120.0, dur_s: float = 60.0) -> None:
    """킥(저음 펄스)+하이햇(고음 짧은 잡음) 클릭 트랙 — 정답 BPM 120."""
    n = int(SR * dur_s)
    audio = np.zeros((2, n), np.float32)
    beat_interval = 60.0 / bpm
    i = 0
    t_beat = 0.0
    while t_beat < dur_s:
        start = int(t_beat * SR)
        # 킥: 60Hz 감쇠 펄스 80ms (다운비트마다)
        if i % 4 == 0:
            kl = int(0.08 * SR)
            kt = np.arange(kl) / SR
            kick = 0.9 * np.exp(-kt * 40) * np.sin(2 * np.pi * 60 * kt)
            audio[0, start:start + kl] += kick
            audio[1, start:start + kl] += kick
        # 하이햇: 잡음 버스트 20ms (매 비트)
        hl = int(0.02 * SR)
        hat = 0.3 * np.random.default_rng(i).standard_normal(hl) * np.exp(
            -np.arange(hl) / SR * 200)
        audio[0, start:start + hl] += hat
        audio[1, start:start + hl] += hat
        i += 1
        t_beat += beat_interval
    peak = np.abs(audio).max()
    audio /= peak * 1.25
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(SR)
        wf.writeframes((audio.T * 32767).astype("<i2").tobytes())


def main() -> None:
    click = TMP / "click_120bpm.wav"
    if not click.exists():
        make_click_track(click)
    print(f"click track: {click} (정답 120 BPM)")

    # ── beat-this ──
    from beat_this.inference import File2Beats
    f2b = File2Beats(checkpoint_path="final0", device="cpu")
    t0 = time.perf_counter()
    beats, downbeats = f2b(str(click))
    dt = time.perf_counter() - t0
    bpm = round(len(beats) / 60.0) if dt > 0 else 0
    print(f"[beat-this] {dt:.1f}s | beats={len(beats)} (~{bpm}BPM) | downbeats={len(downbeats)}")

    t0 = time.perf_counter()
    beats2, db2 = f2b(str(ROOT / ".tmp" / "spike" / "synthetic_4min.wav"))
    print(f"[beat-this 합성4분] {time.perf_counter() - t0:.1f}s | beats={len(beats2)} | downbeats={len(db2)}")

    # ── ADTOF ──
    try:
        import adtof
        print("adtof members:", [m for m in dir(adtof) if not m.startswith("_")][:15])
    except Exception as e:  # noqa: BLE001
        print("adtof import FAIL:", type(e).__name__, str(e)[:120])


if __name__ == "__main__":
    main()
