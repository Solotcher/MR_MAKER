# 제3자 라이선스 고지 / Third-Party Notices

StudioStem AI는 아래 오픈소스 소프트웨어·모델을 사용합니다.
각 항목의 라이선스와 출처를 명시하며, 원문 라이선스는 각 프로젝트 저장소를
참조하십시오. StudioStem 자체 코드는 [MIT](LICENSE)입니다.

---

## 1. 런타임·UI

| 구성요소 | 라이선스 | 비고 |
|---|---|---|
| **PySide6 (Qt for Python)** 6.12.0 | **LGPL-3.0-only** (또는 GPL-3.0 / 상용) | Qt를 **수정 없이 동적 링크**하여 사용. 앱 소스 비공개 가능. LGPL-3.0 전문: https://www.gnu.org/licenses/lgpl-3.0.html |
| onnxruntime-directml 1.24.4 | MIT | 추론 런타임 |
| numpy (<2) | BSD-3-Clause | |
| soundfile 0.14.0 | BSD-3-Clause | |
| protobuf 7.36.2 | BSD-3-Clause | |
| imageio-ffmpeg 0.8.1 | BSD-2-Clause | 아래 FFmpeg 참조 |

## 2. 분리 / 전사

| 구성요소 | 라이선스 | 비고 |
|---|---|---|
| demucs_onnx 0.3.4 | MIT | HT-Demucs ONNX 추론 |
| **basic_pitch** 0.4.0 (Spotify) | **Apache-2.0** | 음원→MIDI 전사 |
| beat_this (CPJKU) | MIT | 코드·**공개 가중치 모두 MIT** |
| mido 1.3.3 | MIT | MIDI I/O |
| music21 10.5.2 | BSD-3-Clause | 악보/MusicXML |
| **ADTOF-pytorch** (`adtof` / adtof-pytorch, xavriley) | **라이선스 파일 없음** | 드럼 전사. 상용/재배포 전 원저작자 확인 권장 |

## 3. 모델 가중치 (별도 다운로드)

| 모델 | 출처 | 라이선스 |
|---|---|---|
| htdemucs (4-stem) ONNX | StemSplitio/htdemucs-onnx (HF) | MIT (원 Meta HT-Demucs와 동일) |
| htdemucs_6s (6-stem) ONNX | StemSplitio/htdemucs-6s-onnx (HF) | MIT |
| beat_this-final0.ckpt | CPJKU/beat_this 릴리스 | MIT |

> 가중치는 저장소에 포함되지 않으며 `scripts/download_models.ps1`로 받습니다.

## 4. FFmpeg

`imageio-ffmpeg`가 번들한 정적 FFmpeg 바이너리(`ffmpeg-win-x86_64-v9.0.2.exe`)를
오디오 디코딩/인코딩에 사용합니다. FFmpeg는 LGPL-2.1+/GPL-2.0+로 배포되며,
FFmpeg 프로젝트: https://ffmpeg.org/legal.html

## 5. 사용자 책임 / User responsibility

이 도구는 **본인이 권리를 보유한 음원**에 사용하십시오. 저작권이 있는 음원을
입력해 얻은 결과물의 사용은 사용자 책임입니다. / Use only audio you own or
have rights to. You are responsible for outputs derived from copyrighted audio.