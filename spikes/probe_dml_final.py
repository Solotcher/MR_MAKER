"""H5 최종 프로브: 그래프 퓨션 비활성화(ORT_DISABLE_ALL) + device_id 명시 조합."""
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort

root = Path(__file__).resolve().parent.parent
model = next(m for m in sorted((root / ".tmp" / "spike" / "models").rglob("*.onnx"))
             if "6s" not in m.name.lower())
x = (np.random.default_rng(0).standard_normal((1, 2, 343980)) * 0.1).astype(np.float32)


def trial(label, opt_level, po, mem=True):
    o = ort.SessionOptions()
    o.graph_optimization_level = opt_level
    o.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    o.enable_mem_pattern = mem
    kw = {"sess_options": o,
          "providers": ["DmlExecutionProvider", "CPUExecutionProvider"]}
    if po is not None:
        kw["provider_options"] = po
    try:
        sess = ort.InferenceSession(str(model), **kw)
        t0 = time.perf_counter()
        out = sess.run(["stems"], {"mix": x})[0]
        print(f"{label}: OK {time.perf_counter() - t0:.2f}s absmax={float(np.abs(out).max()):.4f}")
    except Exception as e:  # noqa: BLE001
        print(f"{label}: FAIL {type(e).__name__} {str(e)[:60]}")


DISABLE_ALL = ort.GraphOptimizationLevel.ORT_DISABLE_ALL
ENABLE_ALL = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
trial("G DISABLE_ALL fusion (default-mem)", DISABLE_ALL, None, True)
trial("H DISABLE_ALL fusion (no-mem-pattern)", DISABLE_ALL, None, False)
trial("I ENABLE_ALL + device_id=0", ENABLE_ALL, [{"device_id": 0}, {}], True)
trial("J DISABLE_ALL + device_id=0", DISABLE_ALL, [{"device_id": 0}, {}], True)
