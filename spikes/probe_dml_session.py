"""H1 검증: DML EP에 disable_mem_pattern + ORT_SEQUENTIAL을 주면 OOM이 사라지는가?

단일 7.8초 청크를 DML로 1회 추론해 성공/실패만 확인하는 최소 실험.
"""
from pathlib import Path

import numpy as np
import onnxruntime as ort

root = Path(__file__).resolve().parent.parent
models = sorted((root / ".tmp" / "spike" / "models").rglob("*.onnx"))
print("models:", [m.name for m in models])
model = next(m for m in models if "6s" not in m.name.lower())

opts = ort.SessionOptions()
opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
opts.enable_mem_pattern = False
opts.enable_mem_reuse = True

sess = ort.InferenceSession(str(model), sess_options=opts,
                            providers=["DmlExecutionProvider", "CPUExecutionProvider"])
print("providers:", sess.get_providers())
x = np.zeros((1, 2, 343980), dtype=np.float32)
out = sess.run(["stems"], {"mix": x})[0]
print("OK shape:", out.shape, "absmax:", float(np.abs(out).max()))
