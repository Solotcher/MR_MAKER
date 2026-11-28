"""separation.engine 계약 테스트 (FR-01-1/2/3, FR-03-1)."""
from __future__ import annotations

import numpy as np
import pytest

from studiostem.audio.io import AudioBuffer
from studiostem.separation.engine import (
    STEMS_2,
    STEMS_6,
    Device,
    SeparationError,
    detect_devices,
    separate,
)

SR = 44100
N = 1024


def _buf() -> AudioBuffer:
    return AudioBuffer(samples=np.zeros((2, N), dtype=np.float32), sample_rate=SR)


def _raw4(n: int = N) -> dict[str, np.ndarray]:
    return {k: np.zeros((2, n), dtype=np.float32)
            for k in ("vocals", "drums", "bass", "other")}


def test_detect_devices_returns_cpu_fallback() -> None:
    devs = detect_devices(_providers=["CPUExecutionProvider"], _adapters_fn=lambda: [])
    assert devs, "CPU 단독 머신에서도 최소 1개 반환"
    assert devs[0].backend == "cpu" and devs[0].index == -1
    assert all(d.backend != "dml" for d in devs)


def test_detect_devices_dml_with_label() -> None:
    adapters = lambda: ["AMD Radeon RX 7600", "Microsoft Basic Display Adapter"]  # noqa: E731
    devs = detect_devices(_providers=["DmlExecutionProvider", "CPUExecutionProvider"],
                          _adapters_fn=adapters)
    assert devs[0].backend == "cpu", "이 PC 정책: CPU 우선, GPU는 후순위"
    assert devs[1].backend == "dml" and devs[1].index == 0
    assert "AMD Radeon RX 7600" in devs[1].label and "DirectML" in devs[1].label
    assert devs[-1].backend == "dml"


def test_separate_2stem_keys() -> None:
    out = separate(_buf(), "2stem", Device("cpu", -1, "CPU"), _infer=lambda b, m, d, p: _raw4(b.samples.shape[1]))
    assert set(out) == set(STEMS_2)
    assert out["vocals"].samples.shape == (2, N)
    assert out["instrumental"].samples.shape == (2, N)


def test_separate_6stem_keys() -> None:
    fake = lambda b, m, d, p: {k: np.zeros((2, b.samples.shape[1]), np.float32) for k in STEMS_6}  # noqa: E731
    out = separate(_buf(), "6stem", Device("cpu", -1, "CPU"), _infer=fake)
    assert set(out) == set(STEMS_6)


def test_separate_invalid_mode() -> None:
    with pytest.raises(ValueError):
        separate(_buf(), "4stem", Device("cpu", -1, "CPU"), _infer=lambda b, m, d, p: _raw4())


def test_oom_retries_fresh_session() -> None:
    calls: list[str] = []

    def fake(buf, mode, device, on_progress):
        calls.append(device.backend)
        if len(calls) == 1:
            raise RuntimeError("RUNTIME_EXCEPTION 8007000E out of memory")
        return _raw4(buf.samples.shape[1])

    out = separate(_buf(), "2stem", Device("dml", 0, "AMD (DirectML)"), _infer=fake)
    assert calls == ["dml", "dml"], "OOM 1회 → 신규 세션 재시도로 성공"
    assert set(out) == set(STEMS_2)


def test_oom_falls_back_to_cpu() -> None:
    calls: list[str] = []

    def fake(buf, mode, device, on_progress):
        calls.append(device.backend)
        if device.backend == "dml":
            raise RuntimeError("RUNTIME_EXCEPTION 8007000E")
        return _raw4(buf.samples.shape[1])

    out = separate(_buf(), "2stem", Device("dml", 0, "AMD (DirectML)"), _infer=fake)
    assert calls == ["dml", "dml", "cpu"], "DML 재시도 후 CPU 폴백(FR-01-3)"
    assert set(out) == set(STEMS_2)


def test_non_oom_dml_error_goes_straight_to_cpu() -> None:
    calls: list[str] = []

    def fake(buf, mode, device, on_progress):
        calls.append(device.backend)
        if device.backend == "dml":
            raise RuntimeError("DirectML initialization failed")
        return _raw4(buf.samples.shape[1])

    out = separate(_buf(), "2stem", Device("dml", 0, "AMD (DirectML)"), _infer=fake)
    assert calls == ["dml", "cpu"], "비-OOM DML 오류는 재시도 없이 CPU로"


def test_oom_cpu_also_fails_raises() -> None:
    def fake(buf, mode, device, on_progress):
        raise RuntimeError("8007000E")

    with pytest.raises(SeparationError):
        separate(_buf(), "2stem", Device("dml", 0, "AMD (DirectML)"), _infer=fake)


def test_progress_callback_called() -> None:
    vals: list[float] = []

    def fake(buf, mode, device, on_progress):
        if on_progress:
            on_progress(0.5)
        return _raw4(buf.samples.shape[1])

    separate(_buf(), "2stem", Device("cpu", -1, "CPU"), on_progress=vals.append, _infer=fake)
    assert len(vals) >= 1
    assert all(0.0 <= v <= 1.0 for v in vals)
    assert vals[-1] == 1.0, "완료 시 1.0 콜백"


def test_fallback_reports_notice() -> None:
    """FR-01-3: DML 폴백 시 사용자 알림 문구를 보고한다."""
    seen: list[str] = []

    def fake(buf, mode, device, on_progress):
        if device.backend == "dml":
            raise RuntimeError("RUNTIME_EXCEPTION 8007000E")
        return _raw4(buf.samples.shape[1])

    separate(_buf(), "2stem", Device("dml", 0, "AMD (DirectML)"),
             _infer=fake, on_notice=seen.append)
    assert any("CPU" in s for s in seen), "폴백 알림에 CPU 전환 안내 포함"


def test_active_dml_index_updated() -> None:
    """FR-01-2: GPU 인덱스 선택이 세션 생성에 반영되도록 활성 인덱스를 갱신한다."""
    import studiostem.separation.engine as eng

    def fake(buf, mode, device, on_progress):
        return _raw4(buf.samples.shape[1])

    separate(_buf(), "2stem", Device("dml", 2, "GPU2"), _infer=fake)
    assert eng._dml_device_index == 2

# ── 청크 진행률 (실제 변환 중 UI 진행 표시, 2026-11-28) ───────────────────────

def test_chunk_sink_parses_progress() -> None:
    from studiostem.separation.engine import _ChunkSink
    got: list[float] = []
    sink = _ChunkSink(got.append)
    sink.write("  chunks: 32 x 343980 samples (7.8 s)\n")  # 무관한 줄 무시
    sink.write("    chunk 8/32: 3.2s elapsed\n")
    sink.write("    chunk 32/32: 9.9s elapsed\n")
    assert got == [8 / 32, 1.0]


def test_default_infer_reports_chunk_progress(monkeypatch) -> None:
    import studiostem.separation.engine as eng

    def fake_separate(input, output_dir=None, **kw):
        print("    chunk 1/4: 1.0s elapsed")
        print("    chunk 4/4: 4.0s elapsed")
        return {"vocals": np.zeros((2, 4)), "instrumental": np.zeros((2, 4))}

    monkeypatch.setattr("demucs_onnx.separate", fake_separate)
    monkeypatch.setattr("demucs_onnx.write_wav", lambda *a, **k: None)
    got: list[float] = []
    buf = AudioBuffer(np.zeros((2, 8), np.float32), SR)
    eng._default_infer(buf, "2stem", Device("cpu", -1, "CPU"), got.append)
    assert got[0] == 0.0, "시작 보고 유지"
    assert any(0 < p < 1 for p in got), "중간 진행 보고(청크 완료)"
    assert got[-1] == 1.0
