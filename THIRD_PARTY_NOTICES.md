# 제3자 라이선스 고지 / Third-Party Notices

StudioStem AI는 아래 오픈소스 소프트웨어·모델을 사용합니다.
각 항목의 라이선스와 출처를 명시하며, 원문 라이선스는 각 프로젝트 저장소를
참조하십시오. StudioStem 자체 코드는 [MIT](LICENSE)입니다.

> **배포 범위 / Scope**: 본 저장소는 **소스 코드만** 배포합니다.
> 실행 파일, 모델 가중치, FFmpeg 바이너리는 이 저장소에서 재배포하지 않으며,
> 사용자가 아래 안내된 공식 경로(pip, 다운로드 스크립트)로 직접 받습니다.
> / This repository distributes **source code only**. Binaries, model weights,
> and FFmpeg are obtained by the user from the official channels below.

---

## 1. 런타임·UI (pip로 설치)

| 구성요소 | 라이선스 | 비고 |
|---|---|---|
| **PySide6 (Qt for Python)** | **LGPL-3.0** (또는 GPL-3.0 / 상용) | Qt를 **수정 없이 동적 링크**하여 사용. LGPL-3.0 전문: https://www.gnu.org/licenses/lgpl-3.0.html · PySide6 소스: https://code.qt.io/pyside/ |
| onnxruntime-directml | MIT | 추론 런타임 |
| torch (PyTorch) | BSD-3-Clause | |
| numpy (<2) | BSD-3-Clause | |
| scipy | BSD-3-Clause | |
| scikit-learn | BSD-3-Clause | |
| soundfile | BSD-3-Clause | |
| huggingface-hub | Apache-2.0 | |
| protobuf | BSD-3-Clause | |
| imageio-ffmpeg | BSD-2-Clause | 아래 FFmpeg 참조 |

## 2. 분리 / 전사

| 구성요소 | 라이선스 | 비고 |
|---|---|---|
| demucs_onnx | MIT | HT-Demucs ONNX 추론 |
| **basic_pitch** (Spotify) | **Apache-2.0** | 음원→MIDI 전사 |
| librosa | ISC | 오디오 분석 |
| resampy | ISC | 리샘플링 |
| pretty_midi | MIT | MIDI |
| mido | MIT | MIDI I/O |
| mir_eval | MIT | |
| music21 | BSD-3-Clause | 악보/MusicXML |
| **ADTOF-pytorch** (`adtof`, xavriley) | **라이선스 파일 없음** | 드럼 전사. pip가 GitHub(xavriley/ADTOF-pytorch)에서 직접 설치하며, 본 저장소는 이 패키지·가중치를 재배포하지 않음. 재배포/상용 전 원저작자 확인 권장 |
| beat_this (CPJKU) | MIT | 코드·**공개 가중치 모두 MIT** |

## 3. 모델 가중치 (별도 다운로드)

| 모델 | 출처 | 라이선스 |
|---|---|---|
| htdemucs (4-stem) ONNX | StemSplitio/htdemucs-onnx (Hugging Face) | MIT (원본 Meta HT-Demucs와 동일) |
| htdemucs_6s (6-stem) ONNX | StemSplitio/htdemucs-6s-onnx (Hugging Face) | MIT |
| beat_this-final0.ckpt | CPJKU/beat_this 공개 체크포인트 | MIT |

> 가중치는 저장소에 포함되지 않으며 `scripts/download_models.ps1`로 받습니다.

## 4. FFmpeg

오디오 디코딩/인코딩에 `imageio-ffmpeg`(BSD-2-Clause)이 설치하는 FFmpeg 바이너리를
사용합니다. 해당 바이너리는 gyan.dev **essentials 빌드로, `--enable-gpl`
(libx264 등 GPL 구성요소 포함)이므로 라이선스는 GPL-3.0**입니다.

본 저장소는 이 바이너리를 재배포하지 않으며, 사용자 환경에서 pip로 설치된
imageio-ffmpeg이 제공하는 것을 사용합니다. FFmpeg: https://ffmpeg.org/legal.html ·
빌드: https://www.gyan.dev/ffmpeg/builds/

## 5. 사용자 책임 / User responsibility

이 도구는 **본인이 권리를 보유한 음원**에 사용하십시오. 저작권이 있는 음원을
입력해 얻은 결과물의 사용은 사용자 책임입니다. / Use only audio you own or
have rights to. You are responsible for outputs derived from copyrighted audio.

이 프로젝트는 Meta, Spotify, Qt Company, CPJKU와 제휴 관계가 없습니다.
/ This project is not affiliated with Meta, Spotify, The Qt Company, or CPJKU.
