"""H2 진단: DML 실행 실패의 원문 에러 메시지를 cp949로 복원한다."""
from pathlib import Path

import numpy as np
import onnxruntime as ort

root = Path(__file__).resolve().parent.parent
model = next(m for m in sorted((root / ".tmp" / "spike" / "models").rglob("*.onnx"))
             if "6s" not in m.name.lower())

opts = ort.SessionOptions()
opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
opts.enable_mem_pattern = False
sess = ort.InferenceSession(str(model), sess_options=opts,
                            providers=["DmlExecutionProvider", "CPUExecutionProvider"])
x = np.zeros((1, 2, 343980), dtype=np.float32)
try:
    out = sess.run(["stems"], {"mix": x})[0]
    print("OK shape:", out.shape, "absmax:", float(np.abs(out).max()))
except UnicodeDecodeError as e:
    raw = e.object[e.start - 400:e.end + 400] if isinstance(e.object, (bytes, bytearray)) else str(e.object).encode("utf-8", "ignore")
    print("RAW decoded (cp949):")
    print(raw.decode("cp949", errors="replace"))
except Exception as e:  # noqa: BLE001
    print("OTHER ERROR:", type(e).__name__, repr(e)[:500])
