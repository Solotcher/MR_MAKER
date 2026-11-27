# 스파이크 결과 — DirectML/Demucs ONNX 실측

- 판정: **conditional-go (DML 불안정 → CPU 폴백 설계, NFR-01 CPU 기준 충족)**
- 환경: AMD Radeon RX 7600 (VRAM 8GB), Ryzen 5 5600X, Windows 11,
  onnxruntime-directml 1.24.4, demucs-onnx 0.3.4, FP32
- 입력: 합성 4분 44.1kHz 스테레오 WAV
- DML 세션 설정: ORT_SEQUENTIAL + mem pattern off + provider_options device_id=0

| 모드 | 디바이스 | 소요(초) | 무음 스템 | 비고 |
|---|---|---|---|---|
| 2-Stem | CPU | 112.5 | bass, vocals | 정상 |
| 6-Stem | CPU | 126.2 | drums, bass, vocals, guitar, piano | 정상 |
| 2-Stem | DML | 실패 | 없음 | [ONNXRuntimeError] : 6 : RUNTIME_EXCEPTION : Non-zero status code returned while |
| 6-Stem | DML | 실패 | 없음 | [ONNXRuntimeError] : 6 : RUNTIME_EXCEPTION : Non-zero status code returned while |

## 스템별 RMS (dBFS)

- htdemucs / cpu: {'drums': -53.8, 'bass': -74.85, 'other': -12.42, 'vocals': -72.09}
- htdemucs_6s / cpu: {'drums': -69.97, 'bass': -82.36, 'other': -12.29, 'vocals': -83.79, 'guitar': -71.66, 'piano': -78.99}

> 주: 합성 입력은 사인 화음만 있어 보컬/베이스 성분이 원래 없음 — 해당 스템의 무음은
> 정상 동작(모델이 에너지를 other에 배분)이며 엔진 오류가 아니다. Task 4의 무결성 검사는
> 개별 스템이 아닌 **MR/믹스 출력**에 적용해야 한다(믹스 RMS -12.4 dBFS로 정상).

## DML 불안정성 디버깅 요약 (2026-11-27, 드라이버 32.0.32015.7029 / DirectML 백엔드 dml-1.15.4)

- 증상: `DmlFusedNode_0_0` 실행 시 0x8007000E(E_OUTOFMEMORY) — VRAM 8GB·RAM 64GB여도 발생.
- ORT 버전 무관(1.24.4/1.20.1/1.19.2 동일), 모델 크기 무관(소형 specialist도 동일), 세션 옵션 부분 완화 없음.
- 관찰 성공률 ~23% (13회 중 3회: device_id 명시 2회, mem pattern off + ORT_DISABLE_ALL 1회) — 비결정적.
- 결론: 이 Adrenalin(2026-10) 빌드와 DML 퓨전 플랜의 호환성 문제. PRD 리스크 표 1행이 정확히 이 상황을 예견함.
- 제품 대응(Task 3): DML 세션은 표준 DML 설정(ORT_SEQUENTIAL + mem pattern off) + device_id 명시로 생성,
  OOM 시 신규 세션 1회 재시도 → CPU 폴백(FR-01-3). 사용자에게 권장 드라이버 안내(NFR 문서).
