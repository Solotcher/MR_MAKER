# StudioStem AI 모델 자산 다운로드 (공개 배포용).
# 저장소에는 모델(수백 MB)이 포함되지 않는다. 클론 후 이 스크립트를 실행하라.
# 사용: powershell -ExecutionPolicy Bypass -File scripts\download_models.ps1
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

$modelRoot = "assets/models"
$beatDir   = "assets/beat_this"
New-Item -ItemType Directory -Force -Path $modelRoot, $beatDir | Out-Null

# ── 1) Demucs ONNX (HT-Demucs 4-stem / 6-stem) — huggingface.co ──────────────
# HF 캐시 레이아웃(models--<org>--<name>/snapshots/<rev>/<file>)을 직접 만든다.
$repos = @{
    "models--StemSplitio--htdemucs-onnx"    = "https://huggingface.co/StemSplitio/htdemucs-onnx/resolve/main/htdemucs.onnx"
    "models--StemSplitio--htdemucs-6s-onnx" = "https://huggingface.co/StemSplitio/htdemucs-6s-onnx/resolve/main/htdemucs_6s.onnx"
}
foreach ($repo in $repos.Keys) {
    $fileName = Split-Path $repos[$repo] -Leaf
    $snapDir  = Join-Path $modelRoot "$repo\snapshots\main"
    New-Item -ItemType Directory -Force -Path $snapDir | Out-Null
    New-Item -ItemType Directory -Force -Path (Join-Path $modelRoot "$repo\refs") | Out-Null
    Set-Content -Path (Join-Path $modelRoot "$repo\refs\main") -Value "main" -NoNewline
    $dst = Join-Path $snapDir $fileName
    if (Test-Path $dst) { Write-Host "이미 있음: $repo/$fileName"; continue }
    Write-Host "다운로드: $repo/$fileName"
    Invoke-WebRequest -Uri $repos[$repo] -OutFile $dst
}

# ── 2) beat_this 체크포인트 (final0) — CPJKU 클라우드 ─────────────────────────
$ckpt = Join-Path $beatDir "beat_this-final0.ckpt"
if (-not (Test-Path $ckpt)) {
    Write-Host "다운로드: beat_this-final0.ckpt"
    Invoke-WebRequest -Uri "https://cloud.cp.jku.at/public.php/dav/files/7ik4RrBKTS273gp" -OutFile $ckpt
} else {
    Write-Host "이미 있음: beat_this-final0.ckpt"
}

Write-Host "완료. assets/models + assets/beat_this 준비됨."