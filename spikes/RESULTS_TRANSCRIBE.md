# 스파이크 결과 — Phase 2 전사 스택 (2026-11-28)

**판정: go** — 전 파이프라인이 CPU만으로 실용 속도. Python 3.11 유지 가능(librosa 0.10.2, 1.x 불필요).

## 측정 (Ryzen 5 5600X, 12T CPU, FP32)

| 구성 요소 | 패키지 | 4분 기준 소요 | 검증 |
|---|---|---|---|
| 음정 악기→MIDI | basic-pitch 0.4.0 (ONNX, `--no-deps`) | **2.6초** (첫 실행 16.4초=모델 로드) | 합성 입력에서 정확 피치(A3/C4), 피치벤드 포함(6,466개) |
| 드럼→GM맵 | adtof-pytorch 0.1.0 (torch 2.15 CPU) | **~6초** | 클릭 60초→166노트, **GM 드럼맵 + is_drum=True 확인**(35킥/38스네어/42햇/47탐), 가중치 패키지 내장(다운로드 불요) |
| BPM/다운비트 | beat-this 1.1.0 (torch CPU) | **8.2초** | 120BPM 클릭 트랙 → 120비트·다운비트 31(예상 30±1) **정확** |
| MusicXML | music21 | **0.2초** 변환 | 유효 .musicxml 58KB 생성 |

## 의존성 구성 (Python 3.11)

```
basic-pitch==0.4.0 (--no-deps) + librosa==0.10.2 + pretty_midi + mir-eval + resampy==0.4.2 + scikit-learn + scipy
torch==2.15.0+cpu + adtof-pytorch(git) + beat-this
numpy<2 (basic-pitch 스택 요구 — Phase 1 venv는 numpy 2.4.6 → 통일 시 하향 필요)
```

- TensorFlow/CoreML/tflite **미설치**로 ONNX 경로만 동작 확인 — exe 번들 부담 없음
- ADTOF 가중치: 패키지 data/ 내장 / beat-this 체크포인트: 첫 실행 다운로드 → **패키징 시 번들 필요(NFR-03)**

## 제한·주의

- 합성 입력은 드럼 성분이 없어 품질 검증은 클릭 트랙으로만 수행 — 실곡 품질은 구현 후 실사용 확인
- ADTOF 출력 악기명이 빈 문자열 → 통합 MIDI 작성 시 GM 드럼 채널/트랙명 명시 필요
- beat-this 체크포인트 오프라인 경로 지정 기능 확인 필요(번들 시)
