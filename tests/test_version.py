"""Tests for CalVer versioning engine and consistency checks."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest

from src.version import (
    bump_version_files,
    check_version_consistency,
    format_version,
    generate_next_version,
    get_version,
    parse_version,
)


def test_get_version_format() -> None:
    ver = get_version()
    year, month, seq = parse_version(ver)
    assert year >= 2025
    assert 1 <= month <= 12
    assert seq >= 1


def test_parse_invalid_version() -> None:
    with pytest.raises(ValueError, match="Invalid version format"):
        parse_version("invalid-version")


def test_format_version() -> None:
    assert format_version(2026, 12, 5) == "2026.12.005"


def test_generate_next_version_same_month() -> None:
    dt = datetime(2026, 12, 15)
    next_v = generate_next_version("2026.12.001", target_date=dt)
    assert next_v == "2026.12.002"


def test_generate_next_version_new_month() -> None:
    dt = datetime(2027, 1, 1)
    next_v = generate_next_version("2026.12.005", target_date=dt)
    assert next_v == "2027.01.001"


def test_check_version_consistency_repo() -> None:
    valid, msg = check_version_consistency()
    assert valid is True
    assert "is valid and consistent" in msg


def test_check_version_consistency_mismatch(tmp_path: Path) -> None:
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    (src_dir / "version.py").write_text('__version__ = "2026.12.001"\n', encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text('version = "2026.12.002"\n', encoding="utf-8")

    valid, msg = check_version_consistency(repo_root=tmp_path)
    assert valid is False
    assert "Version mismatch" in msg


def test_bump_version_files(tmp_path: Path) -> None:
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    (src_dir / "version.py").write_text('__version__ = "2026.12.001"\n', encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text('version = "2026.12.001"\n', encoding="utf-8")
    (tmp_path / "README.md").write_text(
        "![Version](https://img.shields.io/badge/version-2026.12.001-blue.svg)\n",
        encoding="utf-8",
    )

    new_ver = bump_version_files(repo_root=tmp_path, target_date=datetime(2026, 12, 20))
    assert new_ver == "2026.12.002"

    valid, _ = check_version_consistency(repo_root=tmp_path)
    assert valid is True
    assert "2026.12.002" in (tmp_path / "README.md").read_text(encoding="utf-8")
