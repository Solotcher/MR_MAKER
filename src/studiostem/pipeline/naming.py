"""출력 파일명 템플릿 (FR-05-2: {원본파일명}_MR / {원본파일명}_{트랙명})."""
from __future__ import annotations

from pathlib import Path


def build_output_name(source: Path, track: str | None) -> str:
    """확장자를 제외한 원본 이름에 MR/트랙 접미사를 붙인다. 한글·공백 보존."""
    stem = Path(source).stem
    return f"{stem}_MR" if track is None else f"{stem}_{track}"
