# [내부용] 로컬 HF 캐시(.tmp/spike/models)에서 assets/models/로 복사한다.
# 공개 배포 사용자는 scripts/download_models.ps1을 사용하라.
$ErrorActionPreference = "Stop"
$src = ".tmp/spike/models"
$dst = "assets/models"
New-Item -ItemType Directory -Force -Path $dst | Out-Null

foreach ($repo in @("models--StemSplitio--htdemucs-onnx", "models--StemSplitio--htdemucs-6s-onnx")) {
    $srcRepo = Join-Path $src $repo
    if (-not (Test-Path $srcRepo)) { throw "캐시 없음: $srcRepo" }
    $dstRepo = Join-Path $dst $repo
    New-Item -ItemType Directory -Force -Path $dstRepo | Out-Null
    # refs/main → 리비전 해시
    $rev = (Get-Content (Join-Path $srcRepo "refs\main") -Raw).Trim()
    New-Item -ItemType Directory -Force -Path (Join-Path $dstRepo "refs") | Out-Null
    Set-Content -Path (Join-Path $dstRepo "refs\main") -Value $rev -NoNewline
    $snapDir = Join-Path $dstRepo ("snapshots\" + $rev)
    New-Item -ItemType Directory -Force -Path $snapDir | Out-Null
    # 스냅샷의 각 파일을 실제 내용으로 복사(심링크는 통과 복사)
    Get-ChildItem (Join-Path $srcRepo "snapshots\$rev") | ForEach-Object {
        $dstFile = Join-Path $snapDir $_.Name
        Copy-Item $_.FullName $dstFile -Force
        # 복사본이 여전히 링크면 대상 내용으로 강제 치환
        if ((Get-Item $dstFile).Attributes -band [IO.FileAttributes]::ReparsePoint) {
            $content = [System.IO.File]::ReadAllBytes($_.FullName)
            [System.IO.File]::WriteAllBytes($dstFile, $content)
        }
        "번들: $repo/snapshots/$rev/$($_.Name) [$([math]::Round((Get-Item $dstFile).Length/1MB,1)) MB]"
    }
}
# 전사 모델(beat-this 체크포인트)도 함께 번들
& (Join-Path $PSScriptRoot "bundle_transcribe_models.ps1")
"완료"
