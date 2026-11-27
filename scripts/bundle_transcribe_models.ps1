# beat-this 체크포인트를 assets/beat_this/로 번들한다 (NFR-03 오프라인).
# 소스: torch.hub 캐시(~/.cache/torch/hub/checkpoints). beat-this의 load_checkpoint는
# 로컬 경로 우선 해석이므로 번들 경로를 File2Beats(checkpoint_path=...)에 지정하면
# 네트워크 없이 동작한다.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

$src = Join-Path $env:USERPROFILE ".cache\torch\hub\checkpoints\beat_this-final0.ckpt"
if (-not (Test-Path $src)) { throw "캐시 없음: $src (beat-this 첫 실행 후 다시 시도)" }
$dst = "assets\beat_this"
New-Item -ItemType Directory -Force -Path $dst | Out-Null
Copy-Item $src (Join-Path $dst "beat_this-final0.ckpt") -Force
"번들 완료: assets\beat_this\beat_this-final0.ckpt [$([math]::Round((Get-Item (Join-Path $dst 'beat_this-final0.ckpt')).Length/1MB,1)) MB]"
