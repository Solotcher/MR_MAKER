"""H2 진단 2차: 에러 원문 파일 저장 + 소형 specialist 모델로 DML 동작 교차 검증."""
from pathlib import Path

import numpy as np
import onnxruntime as ort

root = Path(__file__).resolve().parent.parent
cache = root / ".tmp" / "spike" / "models"
out_txt = root / ".tmp" / "spike" / "dml_error.txt"


def make_opts():
    o = ort.SessionOptions()
    o.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    o.enable_mem_pattern = False
    return o


def run_model(model_path: Path, provider_options: list[dict] | None = None) -> str:
    kw = {"sess_options": make_opts(),
          "providers": ["DmlExecutionProvider", "CPUExecutionProvider"]}
    if provider_options is not None:
        kw["provider_options"] = provider_options
    sess = ort.InferenceSession(str(model_path), **kw)
    shape = sess.get_inputs()[0].shape
    n = shape[-1] if isinstance(shape[-1], int) else 343980
    x = np.zeros((1, 2, n), dtype=np.float32)
    try:
        out = sess.run(None, {"mix": x})[0]
        return f"OK shape={out.shape} absmax={float(np.abs(out).max()):.6f}"
    except UnicodeDecodeError as e:
        raw = e.object if isinstance(e.object, (bytes, bytearray)) else str(e.object).encode()
        return "ERR: " + raw.decode("cp949", errors="replace")
    except Exception as e:  # noqa: BLE001
        return f"OTHER: {type(e).__name__}: {str(e)[:200]}"


lines = []
main_model = next(m for m in sorted(cache.rglob("*.onnx")) if "6s" not in m.name.lower())
lines.append(f"[main htdemucs default] {run_model(main_model)}")
lines.append(f"[main htdemucs disable_metacommands] {run_model(main_model, [{}])}")

# 소형 specialist 모델 다운로드 (단일 스템, 파일 ~수십MB)
try:
    from huggingface_hub import hf_hub_download
    tiny = hf_hub_download("StemSplitio/htdemucs-ft-vocals-onnx", "htdemucs_ft_vocals.onnx")
    lines.append(f"[tiny specialist] {run_model(Path(tiny))}")
except Exception as e:  # noqa: BLE001
    lines.append(f"[tiny specialist download] FAIL {type(e).__name__}: {e}")

out_txt.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("written:", out_txt)
