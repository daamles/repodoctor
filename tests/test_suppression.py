"""Inline suppression comments: line-level and file-level."""

from __future__ import annotations

from pathlib import Path

from repodoctor.scanner import analyze
from tests import fakes as f


def write(root: Path, name: str, content: str) -> None:
    (root / name).write_bytes(content.encode())


def test_line_comment_suppresses_findings_on_that_line(tmp_path: Path) -> None:
    write(
        tmp_path,
        "a.py",
        f"KEY = '{f.AWS_KEY}'  # repodoctor: ignore\n# {f.FIXME}: real problem\n",
    )
    result = analyze(tmp_path)

    assert [x.line for x in result.findings] == [2]
    assert result.suppressed_findings == 1


def test_line_marker_variants(tmp_path: Path) -> None:
    write(tmp_path, "a.js", f"// {f.FIXME}: x  repodoctor:ignore\n")
    assert analyze(tmp_path).findings == []


def test_file_marker_skips_whole_file(tmp_path: Path) -> None:
    write(tmp_path, "report.md", f"<!-- repodoctor: ignore-file -->\n- {f.FIXME}: quoted\n")
    write(tmp_path, "other.md", f"- {f.FIXME}: counted\n")
    result = analyze(tmp_path)

    assert [x.path for x in result.findings] == ["other.md"]
    assert result.total_files == 2  # still part of the inventory


def test_file_marker_must_be_near_the_top(tmp_path: Path) -> None:
    body = "\n" * 10 + "# repodoctor: ignore-file\n" + f"# {f.FIXME}: x\n"
    write(tmp_path, "late.py", body)
    assert len(analyze(tmp_path).findings) == 1


def test_ignore_file_marker_does_not_suppress_lines(tmp_path: Path) -> None:
    # "ignore-file" on a later line must not act as a line-level "ignore".
    write(tmp_path, "a.py", "\n" * 10 + f"# {f.FIXME}: x repodoctor: ignore-file\n")
    assert len(analyze(tmp_path).findings) == 1
