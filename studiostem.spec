# -*- mode: python ; coding: utf-8 -*-
# StudioStem AI — PyInstaller onedir 패키징 (NFR-03 올인원 배포).
# hooks-contrib가 onnxruntime DLL(DirectML.dll 포함)을 자동 수집하고,
# imageio-ffmpeg의 정적 ffmpeg.exe는 data 파일로 수집한다.
# assets/models(HF 캐시 구조, 약 550MB)는 오프라인 모델 번들(NFR-03)이다.

from PyInstaller.utils.hooks import collect_data_files

datas = [("assets/models", "assets/models"),
         ("assets/beat_this", "assets/beat_this")]
datas += collect_data_files("imageio_ffmpeg")
datas += collect_data_files("basic_pitch")   # 내장 nmp.onnx
datas += collect_data_files("adtof_pytorch")  # 드럼 RNN 가중치
datas += collect_data_files("beat_this")

a = Analysis(
    ["src/studiostem/app.py"],
    pathex=["src"],
    binaries=[],
    datas=datas,
    hiddenimports=[
        "demucs_onnx",
        "onnxruntime",
        "PySide6.QtMultimedia",
        "basic_pitch",
        "basic_pitch.inference",
        "adtof_pytorch",
        "beat_this",
        "beat_this.inference",
        "pretty_midi",
        "soundfile",
        "music21",
        "music21.converter",
        "music21.midi.translate",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Studiostem",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,  # 스모크/진단 출력용 — 배포 안정화 시 windowed 전환 검토
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="Studiostem",
)
