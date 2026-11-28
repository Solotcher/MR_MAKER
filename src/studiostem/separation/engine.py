"""분리 엔진: 디바이스 탐지(FR-01-1/2), demucs-onnx 래핑, 폴백 체계(FR-01-3).

Task 1 스파이크 결론이 반영된 설계:
- 번들 ONNX 모델의 세그먼트는 7.8초로 고정(그래프에 박혀 있음) → ``chunk_s`` 인자는
  인터페이스 안정성을 위해 유지하되 현재 모델에서는 효과가 없다(향후 동적 세그먼트
  모델 도입 시 사용). VRAM 4GB 완주는 OOM→CPU 폴백으로 보장한다.
- DML 세션은 표준 DML EP 설정(ORT_SEQUENTIAL + mem pattern off) + device_id 명시로
  생성한다(이 드라이버에서 기본 열거 경로가 간헐 리소스 오류).
- 폴백 순서: DML 실패(OOM) → 신규 세션 재시도 1회 → CPU. 비-OOM DML 오류는
  재시도 없이 즉시 CPU. CPU까지 실패해야 SeparationError.
"""
from __future__ import annotations

import contextlib
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np

from studiostem.audio.io import AudioBuffer

# NFR-03: 실행 중 모델 다운로드 금지 — 번들된 assets/models 캐시만 사용한다.
# (huggingface_hub가 임포트 시점에 이 값을 읽으므로 모듈 임포트 시점에 설정)
os.environ.setdefault("HF_HUB_OFFLINE", "1")

STEMS_6: tuple[str, ...] = ("vocals", "drums", "bass", "guitar", "piano", "other")
STEMS_2: tuple[str, ...] = ("vocals", "instrumental")
_RAW_2STEM: tuple[str, ...] = ("vocals", "drums", "bass", "other")
_MODEL_SR = 44100  # demucs 모델 고정 샘플레이트

ProgressFn = Callable[[float], None]
NoticeFn = Callable[[str], None]
InferFn = Callable[[AudioBuffer, str, "Device", ProgressFn | None], dict[str, np.ndarray]]

# 활성 DML 어댑터 인덱스(FR-01-2 GPU 인덱스 선택) — separate()가 갱신하고
# 세션 생성 시점(_patch_session)에 읽는다.
_dml_device_index = 0


@dataclass(frozen=True)
class Device:
    """추론 디바이스. backend: "dml" | "cuda" | "cpu"."""

    backend: str
    index: int       # DML/CUDA 어댑터 인덱스, CPU는 -1
    label: str       # 예: "AMD Radeon RX 7700 XT (DirectML)"


class SeparationError(RuntimeError):
    """DML 재시도·CPU 폴백까지 전부 실패했을 때."""


def _error_text(e: BaseException) -> str:
    """ORT의 cp949 로컬라이즈드 메시지가 utf-8 디코딩 실패로 가려지는 문제 보완."""
    raw = getattr(e, "object", None)
    if isinstance(raw, (bytes, bytearray)):
        try:
            return raw.decode("cp949", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    return str(e)


def _is_oom(e: BaseException) -> bool:
    if isinstance(e, MemoryError):
        return True
    t = _error_text(e).lower()
    return "8007000e" in t or "out of memory" in t or "outofmemory" in t


def _is_virtual_adapter(name: str) -> bool:
    low = name.lower()
    return "basic" in low or "microsoft" in low or "virtual" in low


def _enum_adapters() -> list[str]:
    """Win32_VideoController에서 물리 GPU 이름 목록(FR-01-1 라벨링용)."""
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "(Get-CimInstance Win32_VideoController).Name"],
            capture_output=True, text=True, timeout=15)
        return [ln.strip() for ln in r.stdout.splitlines() if ln.strip()]
    except Exception:  # noqa: BLE001
        return []


def detect_devices(_providers: list[str] | None = None,
                   _adapters_fn: Callable[[], list[str]] | None = None) -> list[Device]:
    """실행 가능한 백엔드를 반환. CPU 우선(이 PC 정책: DML OOM 빈발 → GPU 후순위,
    환경설정에서 수동 선택 가능)."""
    if _providers is None:
        import onnxruntime as ort
        _providers = list(ort.get_available_providers())
    adapters_fn = _adapters_fn or _enum_adapters
    adapters = [a for a in adapters_fn() if not _is_virtual_adapter(a)]
    devices: list[Device] = [Device("cpu", -1, "CPU")]
    if "DmlExecutionProvider" in _providers:
        names = adapters or ["DirectML GPU"]
        for i, name in enumerate(names):
            devices.append(Device("dml", i, f"{name} (DirectML)"))
    if "CUDAExecutionProvider" in _providers:
        gpu = next((a for a in adapters), "CUDA GPU")
        devices.append(Device("cuda", 0, f"{gpu} (CUDA)"))
    return devices


def _patch_session(device: Device) -> None:
    """demucs-onnx 세션 생성에 표준 DML 설정 + device_id를 주입한다(1회).

    device_id는 패치 시점에 고정하지 않고 세션 생성 시점의 모듈 전역
    _dml_device_index를 읽어 FR-01-2 GPU 인덱스 전환을 반영한다.
    """
    import onnxruntime as ort
    import demucs_onnx.inference as inf

    if getattr(inf, "_studiostem_patched", False):
        return
    original = inf._make_session

    def patched(onnx_path, providers):
        opts = ort.SessionOptions()
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        if "DmlExecutionProvider" in providers:
            opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
            opts.enable_mem_pattern = False
            po = [{"device_id": max(_dml_device_index, 0)}] + [{} for _ in providers[1:]]
            return ort.InferenceSession(str(onnx_path), sess_options=opts,
                                        providers=list(providers), provider_options=po)
        return original(onnx_path, providers)

    inf._make_session = patched
    inf._studiostem_patched = True  # type: ignore[attr-defined]


def _providers_for(device: Device) -> list[str]:
    if device.backend == "dml":
        return ["DmlExecutionProvider", "CPUExecutionProvider"]
    if device.backend == "cuda":
        return ["CUDAExecutionProvider", "CPUExecutionProvider"]
    return ["CPUExecutionProvider"]


def _model_cache_dir() -> Path:
    """번들 모델 캐시(HF 구조)를 반환한다(NFR-03 오프라인).

    - 개발: <repo>/assets/models
    - PyInstaller 빌드: sys._MEIPASS/assets/models
    """
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        return base / "assets" / "models"
    return Path(__file__).resolve().parents[3] / "assets" / "models"


def ensure_stereo(buf: AudioBuffer) -> AudioBuffer:
    """모노 입력을 demucs용 스테레오로 업믹스한다(메타데이터는 원본 채널 유지)."""
    if buf.samples.shape[0] == 2:
        return buf
    if buf.samples.shape[0] == 1:
        return AudioBuffer(samples=np.repeat(buf.samples, 2, axis=0).copy(),
                           sample_rate=buf.sample_rate)
    # 5.1 등 멀티채널은 Phase 1 범위 밖(FR-02-1) — 명시적으로 실패시켜 안내
    raise SeparationError(f"지원하지 않는 채널 구성: {buf.samples.shape[0]}ch (mono/stereo만 지원)")


class _ChunkSink:
    """demucs-onnx verbose stdout에서 청크 완료 줄만 골라 진행률로 바꾼다."""

    _CHUNK_RE = re.compile(r"chunk\s+(\d+)/(\d+)")

    def __init__(self, on_progress: ProgressFn) -> None:
        self._cb = on_progress

    def write(self, s: str) -> int:
        m = self._CHUNK_RE.search(s)
        if m:
            self._cb(min(int(m[1]) / int(m[2]), 1.0))
        return len(s)

    def flush(self) -> None:
        pass


def _default_infer(buf: AudioBuffer, mode: str, device: Device,
                   on_progress: ProgressFn | None) -> dict[str, np.ndarray]:
    """demucs-onnx 공개 API로 분리한다. 반환: 모델 원본 스템 dict.

    verbose 청크 완료 줄을 파싱해 중간 진행률을 보고한다(0/1만이 아니라).
    """
    import demucs_onnx

    model = "htdemucs" if mode == "2stem" else "htdemucs_6s"
    _patch_session(device)
    if on_progress:
        on_progress(0.0)
    stereo = ensure_stereo(buf)
    with tempfile.TemporaryDirectory(prefix="studiostem_sep_") as td:
        wav_path = Path(td) / "input.wav"
        demucs_onnx.write_wav(wav_path, stereo.samples, stereo.sample_rate)
        kwargs = dict(model=model, providers=_providers_for(device),
                      precision="fp32", progress=False,
                      cache_dir=_model_cache_dir())
        if on_progress:
            with contextlib.redirect_stdout(_ChunkSink(on_progress)):
                stems = demucs_onnx.separate(wav_path, verbose=True, **kwargs)
        else:
            stems = demucs_onnx.separate(wav_path, **kwargs)
    return {k: np.asarray(v, dtype=np.float32) for k, v in stems.items()}


def _pack(raw: dict[str, np.ndarray], mode: str) -> dict[str, AudioBuffer]:
    """모델 원본 스템을 계약 키로 변환. 2stem의 MR(반주) = 비보컬 스템 합(FR-03-1)."""

    def _ab(a: np.ndarray) -> AudioBuffer:
        return AudioBuffer(samples=np.asarray(a, dtype=np.float32), sample_rate=_MODEL_SR)

    if mode == "6stem":
        if set(raw) != set(STEMS_6):
            raise SeparationError(f"모델 출력 스템 불일치: {sorted(raw)}")
        return {k: _ab(raw[k]) for k in STEMS_6}
    if set(raw) != set(_RAW_2STEM):
        raise SeparationError(f"모델 출력 스템 불일치: {sorted(raw)}")
    mr = np.asarray(raw["drums"]) + np.asarray(raw["bass"]) + np.asarray(raw["other"])
    return {"vocals": _ab(raw["vocals"]), "instrumental": _ab(mr)}


def separate(buf: AudioBuffer, mode: str, device: Device,
             chunk_s: float | None = None,
             on_progress: ProgressFn | None = None,
             on_notice: NoticeFn | None = None,
             _infer: InferFn | None = None) -> dict[str, AudioBuffer]:
    """버퍼를 스템으로 분리한다(FR-01-2/3, FR-03-1).

    chunk_s: 번들 모델은 세그먼트 7.8초 고정이라 현재 무효(스파이크 결론). 향후
    동적 세그먼트 모델용으로 인터페이스만 유지. on_notice: 폴백/재시도 알림.
    """
    global _dml_device_index
    if mode not in ("2stem", "6stem"):
        raise ValueError(f"알 수 없는 분리 모드: {mode}")
    infer = _infer or _default_infer
    cpu = Device("cpu", -1, "CPU")
    dev = device
    tried_cpu = dev.backend == "cpu"
    retried = False
    while True:
        if dev.backend == "dml":
            _dml_device_index = max(dev.index, 0)
        try:
            raw = infer(buf, mode, dev, on_progress)
            result = _pack(raw, mode)
            if on_progress:
                on_progress(1.0)
            return result
        except Exception as e:  # noqa: BLE001
            if dev.backend == "cpu":
                raise SeparationError(
                    f"분리 실패(CPU 폴백 후에도): {_error_text(e)[:200]}") from e
            # DML/CUDA 오류: OOM이면 신규 세션 재시도 1회, 그 외는 즉시 CPU 폴백(FR-01-3)
            if _is_oom(e) and not retried:
                if on_notice:
                    on_notice(f"{dev.label}: 메모리 부족 — 재시도합니다")
                retried = True
                continue
            if not tried_cpu:
                if on_notice:
                    on_notice(f"{dev.label}: 처리 실패 — CPU로 전환합니다")
                dev, tried_cpu = cpu, True
                continue
            raise SeparationError(
                f"분리 실패(폴백 소진): {_error_text(e)[:200]}") from e
