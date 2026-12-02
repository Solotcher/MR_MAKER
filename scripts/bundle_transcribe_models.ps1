# [내부용] 로컬 torch.hub 캐시에서 beat_this 체크포인트를 assets/beat_this/로 복사.
# 공개 배포 사용자는 scripts/download_models.ps1을 사용하라.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

$src = Join-Path $env:USERPROFILE ".cache\torch\hub\checkpoints\beat_this-final0.ckpt"
if (-not (Test-Path $src)) { throw "캐시 없음: $src (beat-this 첫 실행 후 다시 시도)" }
$dst = "assets\beat_this"
New-Item -ItemType Directory -Force -Path $dst | Out-Null
Copy-Item $src (Join-Path $dst "beat_this-final0.ckpt") -Force
"번들 완료: assets\beat_this\beat_this-final0.ckpt [$([math]::Round((Get-Item (Join-Path $dst 'beat_this-final0.ckpt')).Length/1MB,1)) MB]"
