"""CPU 베이스라인 실측 (NFR-01): 4분 합성곱, htdemucs / htdemucs_6s, CPU EP."""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402
import demucs_onnx as d  # noqa: E402

from spike_dml import TMP, make_synthetic_wav, rms_dbfs  # noqa: E402

wav = TMP / "synthetic_4min.wav"
if not wav.exists():
    make_synthetic_wav(wav)
cache = TMP / "models"

for name, model in (("cpu_2stem", "htdemucs"), ("cpu_6stem", "htdemucs_6s")):
    t0 = time.perf_counter()
    stems = d.separate(wav, output_dir=TMP / name, model=model,
                       providers=["CPUExecutionProvider"], precision="fp32",
                       cache_dir=cache, progress=True)
    dt = time.perf_counter() - t0
    rms = {k: round(rms_dbfs(v), 2) for k, v in stems.items()}
    print(json.dumps({"model": model, "seconds": round(dt, 1), "rms": rms},
                     ensure_ascii=False), flush=True)
