"""JSON and Markdown report rendering."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from repodoctor import __author__, __version__
from repodoctor.languages import Language
from repodoctor.models import FileInfo, Finding, ScanResult, Severity
from repodoctor.reporters import (
    ReportFormat,
    build_report,
    format_from_path,
    render,
    render_json,
    render_markdown,
)
from repodoctor.scanner import analyze
from tests import fakes as f

FIXED = datetime(2026, 10, 31, 12, 0, 0, tzinfo=UTC)


@pytest.fixture
def result() -> ScanResult:
    return ScanResult(
        root=Path("/repo"),
        files=[
            FileInfo("app.py", 1200, Language.PYTHON),
            FileInfo("db.php", 300, Language.PHP),
        ],
        findings=[
            Finding("RD005", "hardcoded-secret", Severity.ERROR, "app.py", "Possible x: ab****", 3),
            Finding("RD002", "todo-comment", Severity.INFO, "db.php", "note | with pipe", 9),
        ],
        suppressed_findings=1,
    )


def test_json_structure(result: ScanResult) -> None:
    report = build_report(result, FIXED)

    assert report["schema_version"] == 1
    assert report["generator"] == {
        "name": "RepoDoctor",
        "version": __version__,
        "author": __author__,
    }
    assert report["generated_at"] == "2026-10-31T12:00:00Z"
    assert report["summary"]["files"] == 2
    assert report["summary"]["languages"]["python"] == {"files": 1, "bytes": 1200}
    assert report["summary"]["findings"] == {"error": 1, "warning": 0, "info": 1}
    assert report["summary"]["suppressed_findings"] == 1
    assert [r["rule_id"] for r in report["rules"]] == ["RD001", "RD002", "RD003", "RD004", "RD005"]
    assert report["findings"][0] == {
        "rule_id": "RD005",
        "rule_name": "hardcoded-secret",
        "severity": "error",
        "path": "app.py",
        "line": 3,
        "message": "Possible x: ab****",
    }


def test_json_round_trips(result: ScanResult) -> None:
    text = render_json(result, FIXED)
    assert text.endswith("\n")
    assert json.loads(text) == build_report(result, FIXED)


def test_markdown_content(result: ScanResult) -> None:
    md = render_markdown(result, FIXED)

    assert md.splitlines()[0].startswith("<!-- repodoctor: ignore-file")
    assert "# RepoDoctor Report" in md
    assert "2026-10-31 12:00 UTC" in md
    assert "🔴 1 error · 🔵 1 info" in md
    assert "| `RD005` hardcoded-secret | `app.py:3` |" in md
    assert "note \\| with pipe" in md  # pipes escaped inside table cells
    assert "1 finding(s) suppressed" in md
    assert f"made by {__author__}" in md


def test_markdown_clean_repo() -> None:
    md = render_markdown(ScanResult(root=Path("/r"), files=[FileInfo("a.py", 1, Language.PYTHON)]))
    assert "No issues found" in md
    assert "## Findings" not in md


def test_format_from_path() -> None:
    assert format_from_path(Path("r.json")) is ReportFormat.JSON
    assert format_from_path(Path("R.MD")) is ReportFormat.MARKDOWN
    assert format_from_path(Path("r.markdown")) is ReportFormat.MARKDOWN
    assert format_from_path(Path("r.txt")) is None


def test_reports_never_contain_raw_secrets(tmp_path: Path) -> None:
    (tmp_path / "config.py").write_bytes(
        f"AWS = '{f.AWS_KEY}'\n# {f.TODO}: rotate {f.STRIPE_KEY}\n".encode()
    )
    result = analyze(tmp_path)
    for fmt in ReportFormat:
        text = render(result, fmt)
        assert f.AWS_KEY not in text
        assert f.STRIPE_KEY not in text


def test_generated_report_does_not_trigger_on_rescan(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_bytes(f"# {f.FIXME}: x\nK = '{f.AWS_KEY}'\n".encode())
    first = analyze(tmp_path)
    (tmp_path / "report.md").write_text(render(first, ReportFormat.MARKDOWN), encoding="utf-8")
    (tmp_path / "report.json").write_text(render(first, ReportFormat.JSON), encoding="utf-8")

    second = analyze(tmp_path)
    assert {x.path for x in second.findings} == {"a.py"}
