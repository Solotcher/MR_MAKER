"""Task 1 스파이크: DirectML에서 Demucs ONNX 실측 (go/no-go).

합성 4분 44.1kHz 스테레오 WAV를 생성해
  - htdemucs (2-Stem karaoke 경로: 전체 스템 1회 추론, MR = mix - vocals)
  - htdemucs_6s (6-Stem)
을 CPU → DML 순으로 실행, 소요 시간과 출력 RMS를 측정한다.

DML 세션은 표준 DML EP 설정(ORT_SEQUENTIAL + mem pattern off) + device_id 명시
(provider_options)로 생성한다. 실행별 try/except로 DML 실패가 전체를 죽이지 않고
RESULTS.md에 실패로 기록된다.

판정 기준(NFR-01, 4분 기준): DML 2-Stem <=30초 go / <=120초 조건부 go / 초과 또는
불안정 = CPU 기준으로 판정. CPU 2-Stem <=120초면 조건부 go(폴백 설계 유효).
"""
from __future__ import annotations

import json
import time
import wave
from pathlib import Path

import numpy as np

SR = 44100
DURATION_S = 240
ROOT = Path(__file__).resolve().parent.parent
TMP = ROOT / ".tmp" / "spike"
RESULTS = Path(__file__).resolve().parent / "RESULTS.md"

DML_PROVIDERS = ["DmlExecutionProvider", "CPUExecutionProvider"]
CPU_PROVIDERS = ["CPUExecutionProvider"]


def make_synthetic_wav(path: Path) -> None:
    """사인 코드 혼합 4분 스테레오 WAV 생성 (16-bit PCM)."""
    t = np.arange(SR * DURATION_S, dtype=np.float64) / SR
    chord_notes = [
        (220.0, 261.63, 329.63),  # Am
        (174.61, 220.0, 261.63),  # F
        (130.81, 164.81, 196.0),  # C
        (196.0, 246.94, 293.66),  # G
    ]
    seg = SR * 5
    wave_l = np.zeros_like(t)
    for i in range(DURATION_S // 5):
        notes = chord_notes[i % len(chord_notes)]
        sl = slice(i * seg, (i + 1) * seg)
        ts = t[sl]
        for f in notes:
            wave_l[sl] += 0.15 * np.sin(2 * np.pi * f * ts)
        wave_l[sl] *= 0.7 + 0.3 * np.sin(2 * np.pi * 4.0 * ts)
    wave_r = np.roll(wave_l, 220)
    audio = np.stack([wave_l, wave_r], axis=0)
    peak = np.abs(audio).max()
    audio = audio / peak * 0.8
    pcm = (audio.T * 32767).astype(np.int16)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())


def rms_dbfs(x: np.ndarray) -> float:
    r = float(np.sqrt(np.mean(np.square(x.astype(np.float64)))))
    return 20.0 * np.log10(max(r, 1e-12))


def patch_dml_session() -> None:
    """DML EP 표준 세션 설정 주입 (스파이크 확정):

    1) ORT_SEQUENTIAL + enable_mem_pattern=False: DML EP 요구 사항
       (미준수 시 DmlGraphFusionHelper 0x8007000E 간헐 발생)
    2) provider_options device_id 명시: 기본 열거 경로가 이 드라이버에서
       리소스 할당 실패를 일으키는 사례 관찰 (probe_dml_final.py)
    """
    import onnxruntime as ort
    import demucs_onnx.inference as inf

    def patched(onnx_path, providers):
        sess_opts = ort.SessionOptions()
        sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        if "DmlExecutionProvider" in providers:
            sess_opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
            sess_opts.enable_mem_pattern = False
            po = [{"device_id": 0}] + [{} for _ in providers[1:]]
            return ort.InferenceSession(str(onnx_path), sess_options=sess_opts,
                                        providers=list(providers), provider_options=po)
        return ort.InferenceSession(str(onnx_path), sess_options=sess_opts,
                                    providers=list(providers))

    inf._make_session = patched


def run_once(name: str, model: str, providers: list[str], wav: Path, cache: Path) -> dict:
    import demucs_onnx as d

    t0 = time.perf_counter()
    stems = d.separate(
        wav,
        output_dir=TMP / name,
        model=model,
        providers=providers,
        precision="fp32",
        cache_dir=cache,
        progress=False,
    )
    elapsed = time.perf_counter() - t0
    rms = {k: round(rms_dbfs(v), 2) for k, v in stems.items()}
    silent = [k for k, v in rms.items() if v < -60.0]
    return {"model": model, "providers": providers, "seconds": round(elapsed, 1),
            "stems_rms_dbfs": rms, "silent_stems": silent}


def main() -> None:
    wav = TMP / "synthetic_4min.wav"
    cache = TMP / "models"
    if not wav.exists():
        make_synthetic_wav(wav)
    patch_dml_session()
    print(f"synthetic wav: {wav} ({DURATION_S}s @ {SR}Hz)", flush=True)

    runs = []
    plan = [
        ("2stem_cpu", "htdemucs", CPU_PROVIDERS, "cpu"),
        ("6stem_cpu", "htdemucs_6s", CPU_PROVIDERS, "cpu"),
        ("2stem_dml", "htdemucs", DML_PROVIDERS, "dml"),
        ("6stem_dml", "htdemucs_6s", DML_PROVIDERS, "dml"),
    ]
    for name, model, providers, device in plan:
        try:
            r = run_once(name, model, providers, wav, cache)
            r["device"] = device
            runs.append(r)
            print(json.dumps(r, ensure_ascii=False), flush=True)
        except Exception as e:  # noqa: BLE001
            err = str(e)
            if isinstance(e, __import__("builtins").UnicodeDecodeError):
                raw = getattr(e, "object", b"")
                err = raw.decode("cp949", errors="replace") if isinstance(raw, (bytes, bytearray)) else str(e)
            runs.append({"model": model, "device": device, "error": err[:200]})
            print(f"{name}: ERROR {err[:160]}", flush=True)

    dml_2 = next((r for r in runs if r["model"] == "htdemucs" and r["device"] == "dml" and "seconds" in r), None)
    cpu_2 = next((r for r in runs if r["model"] == "htdemucs" and r["device"] == "cpu" and "seconds" in r), None)
    if dml_2 and dml_2["seconds"] <= 30:
        verdict = "go"
    elif dml_2 and dml_2["seconds"] <= 120:
        verdict = "conditional-go (DML, 청크/재시도 튜닝 필요)"
    elif cpu_2 and cpu_2["seconds"] <= 120:
        verdict = "conditional-go (DML 불안정 → CPU 폴백 설계, NFR-01 CPU 기준 충족)"
    else:
        verdict = "no-go"

    lines = [
        "# 스파이크 결과 — DirectML/Demucs ONNX 실측",
        "",
        f"- 판정: **{verdict}**",
        "- 환경: AMD Radeon RX 7600 (VRAM 8GB), Ryzen 5 5600X, Windows 11,",
        "  onnxruntime-directml 1.24.4, demucs-onnx 0.3.4, FP32",
        "- 입력: 합성 4분 44.1kHz 스테레오 WAV",
        "- DML 세션 설정: ORT_SEQUENTIAL + mem pattern off + provider_options device_id=0",
        "",
        "| 모드 | 디바이스 | 소요(초) | 무음 스템 | 비고 |",
        "|---|---|---|---|---|",
    ]
    for r in runs:
        mode = "2-Stem" if r["model"] == "htdemucs" else "6-Stem"
        note = r.get("error", "정상")[:80]
        lines.append(f"| {mode} | {r['device'].upper()} | {r.get('seconds', '실패')} | "
                     f"{', '.join(r.get('silent_stems', [])) or '없음'} | {note} |")
    lines += ["", "## 스템별 RMS (dBFS)", ""]
    for r in runs:
        if "stems_rms_dbfs" in r:
            lines.append(f"- {r['model']} / {r['device']}: {r['stems_rms_dbfs']}")
    RESULTS.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nverdict: {verdict}", flush=True)
    print(f"results written: {RESULTS}", flush=True)


if __name__ == "__main__":
    main()
