# StudioStem AI — 이 PC 전용 실행 런처
# 더블클릭 또는: powershell -File StudioStem.exe.launcher.ps1
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

if (-not (Test-Path ".venv\Scripts\python.exe")) { throw ".venv이 없습니다 — pyproject 기준 설치 필요" }
$env:PYTHONPATH = "src"
.venv\Scripts\python -m studiostem.app
