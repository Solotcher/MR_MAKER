from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_license_is_mit() -> None:
    text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert "MIT License" in text and "Permission is hereby granted" in text


def test_third_party_notices_covers_all_deps() -> None:
    t = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    for needle in ("PySide6", "LGPL", "basic_pitch", "Apache", "beat_this",
                   "StemSplitio", "adtof", "FFmpeg", "imageio-ffmpeg"):
        assert needle in t, f"고지 누락: {needle}"


def test_model_download_script_targets_public_sources() -> None:
    t = (ROOT / "scripts" / "download_models.ps1").read_text(encoding="utf-8")
    assert "huggingface.co" in t, "공개 소스 URL"
    assert "assets/models" in t and "assets/beat_this" in t


def test_readme_has_ko_en_and_legal_notice() -> None:
    t = (ROOT / "README.md").read_text(encoding="utf-8")
    for needle in ("StudioStem", "English", "한국어", "THIRD_PARTY_NOTICES",
                   "download_models.ps1", "MIT"):
        assert needle in t, f"README 누락: {needle}"
    assert "사용자 책임" in t or "user responsibility" in t.lower()


def test_no_personal_paths_in_public_docs() -> None:
    for name in ("README.md", "THIRD_PARTY_NOTICES.md", "LICENSE"):
        t = (ROOT / name).read_text(encoding="utf-8")
        assert "C:\\Users\\User" not in t, f"개인 경로 노출: {name}"


def test_no_shortcut_files_tracked() -> None:
    import subprocess
    out = subprocess.run(["git", "ls-files"], cwd=ROOT,
                         capture_output=True, text=True).stdout
    assert ".lnk" not in out, "바로가기 파일 추적 중"