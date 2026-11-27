"""H4: onnxruntime-directml 버전 바이센트 — 버전별 DML 1청크 추론 성공 여부."""
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

root = Path(__file__).resolve().parent.parent
model_path = next(m for m in sorted((root / ".tmp" / "spike" / "models").rglob("*.onnx"))
                  if "6s" not in m.name.lower())
rng = np.random.default_rng(0)
x = (rng.standard_normal((1, 2, 343980)) * 0.1).astype(np.float32)

PROBE = r'''
import sys, time
import numpy as np
import onnxruntime as ort
model = sys.argv[1]
x = (np.random.default_rng(0).standard_normal((1, 2, 343980)) * 0.1).astype(np.float32)
for label, po in (("default", None), ("noMeta", [{"disable_metacommands": True}, {}])):
    try:
        o = ort.SessionOptions()
        o.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        o.enable_mem_pattern = False
        kw = {"sess_options": o, "providers": ["DmlExecutionProvider", "CPUExecutionProvider"]}
        if po is not None:
            kw["provider_options"] = po
        sess = ort.InferenceSession(model, **kw)
        t0 = time.perf_counter()
        out = sess.run(["stems"], {"mix": x})[0]
        dt = time.perf_counter() - t0
        print(f"    {label}: OK {dt:.2f}s absmax={float(np.abs(out).max()):.4f}")
    except Exception as e:
        print(f"    {label}: FAIL {type(e).__name__} {str(e)[:70]}")
'''

versions = ["1.23.2", "1.22.2", "1.20.1", "1.19.2"]
for v in versions:
    r = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet",
                        "--disable-pip-version-check", "--force-reinstall", "--no-deps",
                        f"onnxruntime-directml=={v}"], capture_output=True, text=True)
    if r.returncode != 0:
        print(f"ORT {v}: install FAIL {r.stderr.strip()[-120:]}")
        continue
    print(f"ORT {v}:")
    subprocess.run([sys.executable, "-c", PROBE, str(model_path)])
