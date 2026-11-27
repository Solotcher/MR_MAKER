"""pipeline.naming 계약 테스트 (FR-05-2 파일명 템플릿)."""
from __future__ import annotations

from pathlib import Path

from studiostem.pipeline.naming import build_output_name


def test_naming_mr() -> None:
    assert build_output_name(Path("노래 방구석 마스터.wav"), None) == "노래 방구석 마스터_MR"


def test_naming_track() -> None:
    assert build_output_name(Path("노래 방구석 마스터.wav"), "drums") == "노래 방구석 마스터_drums"
