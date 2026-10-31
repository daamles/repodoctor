from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from repodoctor.languages import Language
from repodoctor.walker import ScanError, scan


def _snapshot(root: Path) -> dict[str, tuple[int, int]]:
    """Map every file to (size, mtime_ns) so we can prove nothing changed."""
    return {
        p.relative_to(root).as_posix(): (p.stat().st_size, p.stat().st_mtime_ns)
        for p in root.rglob("*")
        if p.is_file()
    }


def test_scan_finds_source_files(sample_repo: Path) -> None:
    result = scan(sample_repo)
    paths = {f.path for f in result.files}

    assert paths == {
        "README.md",
        "app.py",
        "pkg/util.py",
        "web/App.JSX",
        "web/index.php",
        "web/main.js",
    }


def test_scan_excludes_noise_directories(sample_repo: Path) -> None:
    result = scan(sample_repo)
    paths = {f.path for f in result.files}

    assert not any(p.startswith(("node_modules/", ".git/")) for p in paths)
    assert not any("__pycache__" in p for p in paths)
    assert result.skipped_dirs == 3


def test_language_counts(sample_repo: Path) -> None:
    counts = scan(sample_repo).language_counts()

    assert counts[Language.PYTHON] == 2
    assert counts[Language.JAVASCRIPT] == 2
    assert counts[Language.PHP] == 1
    assert counts[Language.OTHER] == 1


def test_sizes_are_recorded(sample_repo: Path) -> None:
    result = scan(sample_repo)
    by_path = {f.path: f for f in result.files}

    assert by_path["app.py"].size_bytes == len("print('hello')\n")
    assert result.total_bytes == sum(f.size_bytes for f in result.files)


def test_scan_is_read_only(sample_repo: Path) -> None:
    before = _snapshot(sample_repo)
    scan(sample_repo)
    assert _snapshot(sample_repo) == before


def test_scan_does_not_execute_code(tmp_path: Path) -> None:
    marker = tmp_path / "PWNED"
    (tmp_path / "evil.py").write_text(f"open({str(marker)!r}, 'w').write('x')\n", encoding="utf-8")
    scan(tmp_path)
    assert not marker.exists()


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks need privileges on Windows")
def test_symlinks_are_not_followed(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.py").write_text("x = 1\n", encoding="utf-8")

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "real.py").write_text("y = 2\n", encoding="utf-8")
    os.symlink(outside, repo / "linked_dir")
    os.symlink(outside / "secret.py", repo / "linked_file.py")

    paths = {f.path for f in scan(repo).files}
    assert paths == {"real.py"}


def test_missing_root_raises(tmp_path: Path) -> None:
    with pytest.raises(ScanError, match="does not exist"):
        scan(tmp_path / "nope")


def test_file_root_raises(tmp_path: Path) -> None:
    f = tmp_path / "file.py"
    f.write_text("", encoding="utf-8")
    with pytest.raises(ScanError, match="Not a directory"):
        scan(f)


def test_empty_repo(tmp_path: Path) -> None:
    result = scan(tmp_path)
    assert result.total_files == 0
    assert result.language_counts() == {}
