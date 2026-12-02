# StudioStem AI 모델 자산 다운로드 (공개 배포용).
# 저장소에는 모델(수백 MB)이 포함되지 않는다. 클론 후 이 스크립트를 실행하라.
# 사용: powershell -ExecutionPolicy Bypass -File scripts\download_models.ps1
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

# 다운로드 후 최소 크기 검사 — Nextcloud 등이 HTML 안내 페이지(114바이트)를
# 돌려주는 실패를 조용히 통과시키지 않기 위함이다.
function Save-Model([string]$Url, [string]$Dst) {
    if (Test-Path $Dst) { Write-Host "이미 있음: $Dst"; return }
    Write-Host "다운로드: $Url"
    Invoke-WebRequest -Uri $Url -OutFile $Dst
    if ((Get-Item $Dst).Length -lt 1MB) {
        Remove-Item $Dst -Force
        throw "다운로드 실패(비정상 응답): $Url"
    }
}

$modelRoot = "assets/models"
$beatDir   = "assets/beat_this"
New-Item -ItemType Directory -Force -Path $modelRoot, $beatDir | Out-Null

# ── 1) Demucs ONNX (HT-Demucs 4-stem / 6-stem) — huggingface.co ──────────────
# HF 캐시 레이아웃(models--<org>--<name>/refs/main + snapshots/main/<file>)을
# 직접 만든다. 앱은 HF_HUB_OFFLINE=1 + cache_dir=assets/models로 읽는다.
$repos = @{
    "models--StemSplitio--htdemucs-onnx"    = "https://huggingface.co/StemSplitio/htdemucs-onnx/resolve/main/htdemucs.onnx"
    "models--StemSplitio--htdemucs-6s-onnx" = "https://huggingface.co/StemSplitio/htdemucs-6s-onnx/resolve/main/htdemucs_6s.onnx"
}
foreach ($repo in $repos.Keys) {
    $snapDir = Join-Path $modelRoot "$repo\snapshots\main"
    New-Item -ItemType Directory -Force -Path $snapDir, (Join-Path $modelRoot "$repo\refs") | Out-Null
    Set-Content -Path (Join-Path $modelRoot "$repo\refs\main") -Value "main" -NoNewline
    Save-Model $repos[$repo] (Join-Path $snapDir (Split-Path $repos[$repo] -Leaf))
}

# ── 2) beat_this 체크포인트 (final0) — CPJKU 클라우드(WebDAV 공유) ────────────
# 주의: 파일 경로(/final0.ckpt)까지 붙여야 실제 체크포인트가 내려온다.
Save-Model "https://cloud.cp.jku.at/public.php/dav/files/7ik4RrBKTS273gp/final0.ckpt" `
           (Join-Path $beatDir "beat_this-final0.ckpt")

Write-Host "완료. assets/models + assets/beat_this 준비됨."
