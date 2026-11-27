"""ORT 1.17.1 DirectML 1청크 프루브."""
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort

print("ort:", ort.__version__)
dml_dll = Path(ort.__path__[0]) / "capi" / "DirectML.dll"
if dml_dll.exists():
    print("DirectML.dll:", dml_dll.stat().st_size, "bytes")
model = next(m for m in sorted(Path(".tmp/spike/models").rglob("*.onnx"))
             if "6s" not in m.name.lower())
x = (np.random.default_rng(0).standard_normal((1, 2, 343980)) * 0.1).astype(np.float32)
for label, po in (("default", None), ("noMeta", [{"disable_metacommands": True}, {}])):
    try:
        o = ort.SessionOptions()
        o.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        o.enable_mem_pattern = False
        kw = {"sess_options": o,
              "providers": ["DmlExecutionProvider", "CPUExecutionProvider"]}
        if po is not None:
            kw["provider_options"] = po
        sess = ort.InferenceSession(str(model), **kw)
        t0 = time.perf_counter()
        out = sess.run(["stems"], {"mix": x})[0]
        print(f"{label}: OK {time.perf_counter() - t0:.2f}s absmax={float(np.abs(out).max()):.4f}")
    except Exception as e:  # noqa: BLE001
        print(f"{label}: FAIL {type(e).__name__} {str(e)[:70]}")
