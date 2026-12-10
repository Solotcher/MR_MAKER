# StudioStem AI

Windows 로컬에서 **음원·영상 → 2/6-스템 분리 + 트랙별 MIDI 채보**를 한 번에 처리하는
데스크톱 앱입니다. MR(반주) 생성부터 DAW(Cubase 등) 가져오기용 MIDI·MusicXML까지
오프라인으로 처리합니다.

> **이 프로젝트는 100% AI(코딩 에이전트)로 개발되었습니다.**
> 개발에 사용된 AI: DeepSeek V4.1 Flash · GLM-5.3 Flash
>
> This project was developed 100% by AI (coding agents):
> DeepSeek V4.1 Flash · GLM-5.3 Flash.

[한국어](#한국어) · [English](#english)

---

## 한국어

### 기능
- **2-스템 / 6-스템 분리** — 보컬·MR(2), 또는 drums/bass/vocals/guitar/piano/other(6)
- **트랙별 MIDI·악보** — 트랙별 `.mid` + 통합 Type-1 `.mid`(트랙명·템포 트랙·GM 드럼 채널 10), MusicXML
- **영상 입력** — mp4/mkv/mov/webm/avi/m4v 직접 큐 투입, 또는 "영상 음원 추출"(mp3 320k)
- **보컬 잔류 비율** — 0~100% 슬라이더로 MR에 백보컬을 원하는 만큼 남김
- **큐 관리** — 개별 제거/전체 비우기, 작업별 단계·진행률·산출물 상세 패널
- **CPU 우선** — GPU(DML)는 수동 선택, 실측상 CPU가 더 빠른 구간이 많음

### 사용된 AI 모델
앱 추론에 사용하는 오픈소스 모델 — 가중치는 `scripts/download_models.ps1`로 별도 다운로드:

| 모델 | 용도 | 출처 |
|---|---|---|
| HT-Demucs (ONNX, 4/6-stem) | 음원 분리 (보컬·MR / 6스템) | StemSplitio (Hugging Face) |
| Basic Pitch | 멜로디·화성 MIDI 전사 | Spotify |
| beat_this | 비트·다운비트 추적 | CPJKU |
| ADTOF-pytorch | 드럼 MIDI 전사 | xavriley (GitHub) |

라이선스·출처 상세: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)

### 요구사항
- Windows 10/11 (x64)
- Python 3.11+
- 디스크 여유 약 2GB (모델 가중치 포함)

### 설치
```powershell
git clone <이 저장소 URL>
cd MR_MAKER
python -m venv .venv
.venv\Scripts\python -m pip install -e .
# 중요: demucs-onnx가 onnxruntime을 덮어쓰므로 마지막에 재설치
.venv\Scripts\python -m pip install --force-reinstall --no-deps onnxruntime-directml==1.24.4
```

### 모델 준비 (필수)
모델 가중치는 저장소에 포함되지 않습니다. 최초 1회:
```powershell
powershell -ExecutionPolicy Bypass -File scripts\download_models.ps1
```

### 실행 / 빌드
```powershell
.venv\Scripts\python -m studiostem.app        # 개발 실행
powershell -ExecutionPolicy Bypass -File scripts\build.ps1   # exe 빌드 → dist\Studiostem\
```

### 테스트 (개발자)
```powershell
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m pytest
```

### 라이선스
- 이 프로젝트: **MIT** ([LICENSE](LICENSE))
- 제3자·모델 고지: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) (PySide6 LGPL-3.0 포함)

### 사용자 책임
이 도구는 **본인이 권리를 보유한 음원**에 사용하십시오. 저작권이 있는 음원을
입력해 얻은 결과물의 사용은 사용자 책임입니다.

---

## English

### Features
- **2-stem / 6-stem separation** — vocals/MR (2), or drums/bass/vocals/guitar/piano/other (6)
- **Per-track MIDI & score** — per-track `.mid` plus a combined Type-1 `.mid` (track names, tempo track, GM drum channel 10), MusicXML
- **Video input** — feed mp4/mkv/mov/webm/avi/m4v straight into the queue, or "extract audio" (mp3 320k)
- **Vocal retention ratio** — 0–100% slider keeps as much backing vocal in the MR as you want
- **Queue management** — remove one/clear all, per-job stage·progress·outputs detail panel
- **CPU-first** — GPU (DML) is a manual option; CPU is faster on several workloads by measurement

### AI models used
Open-source models used for inference — weights are downloaded separately via `scripts/download_models.ps1`:

| Model | Purpose | Source |
|---|---|---|
| HT-Demucs (ONNX, 4/6-stem) | Music separation (vocals/MR / 6 stems) | StemSplitio (Hugging Face) |
| Basic Pitch | Melody & harmony MIDI transcription | Spotify |
| beat_this | Beat / downbeat tracking | CPJKU |
| ADTOF-pytorch | Drum MIDI transcription | xavriley (GitHub) |

License & source details: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)

### Requirements
- Windows 10/11 (x64)
- Python 3.11+
- ~2GB free disk (including model weights)

### Install
```powershell
git clone <this repo URL>
cd MR_MAKER
python -m venv .venv
.venv\Scripts\python -m pip install -e .
# Important: demucs-onnx overwrites onnxruntime, so reinstall last
.venv\Scripts\python -m pip install --force-reinstall --no-deps onnxruntime-directml==1.24.4
```

### Models (required)
Weights are not in the repo. Once:
```powershell
powershell -ExecutionPolicy Bypass -File scripts\download_models.ps1
```

### Run / build
```powershell
.venv\Scripts\python -m studiostem.app
powershell -ExecutionPolicy Bypass -File scripts\build.ps1   # → dist\Studiostem\
```

### Tests (developers)
```powershell
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m pytest
```

### License
- Project: **MIT** ([LICENSE](LICENSE))
- Third-party & model notices: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) (includes PySide6 LGPL-3.0)

### User responsibility
Use only audio you own or have rights to. You are responsible for outputs
derived from copyrighted audio.