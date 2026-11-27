"""H3: 정확한 승리 설정 확정 — provider_options 변인 매트릭스 + 1청크 시간 측정."""
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort

root = Path(__file__).resolve().parent.parent
cache = root / ".tmp" / "spike" / "models"
rng = np.random.default_rng(0)
x = (rng.standard_normal((1, 2, 343980)) * 0.1).astype(np.float32)  # 비무음 입력


def trial(label: str, po: list[dict] | None, mem_pattern: bool) -> None:
    o = ort.SessionOptions()
    o.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    o.enable_mem_pattern = mem_pattern
    kw = {"sess_options": o,
          "providers": ["DmlExecutionProvider", "CPUExecutionProvider"]}
    if po is not None:
        kw["provider_options"] = po
    try:
        sess = ort.InferenceSession(str(model), **kw)
        t0 = time.perf_counter()
        out = sess.run(["stems"], {"mix": x})[0]
        dt = time.perf_counter() - t0
        print(f"{label}: OK {dt:.2f}s absmax={float(np.abs(out).max()):.4f}")
    except Exception as e:  # noqa: BLE001
        msg = str(e)[:80]
        print(f"{label}: FAIL {type(e).__name__} {msg}")


model = next(m for m in sorted(cache.rglob("*.onnx")) if "6s" not in m.name.lower())
trial("A default-po(default-mem)     ", None, True)
trial("B no-po(no-mem-pattern)      ", None, False)
trial("C po=[{},{}]  (no-mem-pattern)", [{}, {}], False)
trial("D po=[noMeta,{}]             ", [{"disable_metacommands": True}, {}], False)
trial("E po=[{},{}]  (default-mem)  ", [{}, {}], True)
trial("F po=[noMeta,{}] (default-mem)", [{"disable_metacommands": True}, {}], True)
