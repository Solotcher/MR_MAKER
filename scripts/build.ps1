# StudioStem AI 빌드 스크립트 (Task 9).
# 사전 조건: .venv (Python 3.11, pyproject deps 설치 + onnxruntime-directml 재설치),
#            assets/models 번들(scripts/bundle_models.ps1)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

.venv\Scripts\python -m PyInstaller --clean -y studiostem.spec
if ($LASTEXITCODE -ne 0) { throw "빌드 실패" }
"빌드 완료: dist\Studiostem\Studiostem.exe"
