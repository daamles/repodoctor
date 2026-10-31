from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from repodoctor import __version__
from repodoctor.cli import app

runner = CliRunner()


def test_version() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert __version__ in result.stdout


def test_scan_command_prints_report(sample_repo: Path) -> None:
    result = runner.invoke(app, ["scan", str(sample_repo)])
    out = result.stdout

    assert result.exit_code == 0, result.output
    assert "RepoDoctor" in out
    assert "read-only" in out
    for heading in ("Languages", "Largest files"):
        assert heading in out
    for label in ("Python", "PHP", "JavaScript", "Other"):
        assert label in out
    assert "Scanned 6 files" in out
    assert "3 dirs pruned" in out


def test_scan_reports_gitignore(tmp_path: Path) -> None:
    (tmp_path / ".gitignore").write_bytes(b"*.log\n")
    (tmp_path / "a.log").write_bytes(b"")
    (tmp_path / "b.py").write_bytes(b"")

    out = runner.invoke(app, ["scan", str(tmp_path)]).stdout
    assert ".gitignore respected" in out
    assert "1 file ignored by .gitignore" in out

    out = runner.invoke(app, ["scan", str(tmp_path), "--no-gitignore"]).stdout
    assert ".gitignore disabled" in out
    assert "Scanned 3 files" in out


def test_top_zero_hides_largest_files(sample_repo: Path) -> None:
    out = runner.invoke(app, ["scan", str(sample_repo), "--top", "0"]).stdout
    assert "Largest files" not in out


def test_negative_top_is_rejected(sample_repo: Path) -> None:
    result = runner.invoke(app, ["scan", str(sample_repo), "--top", "-1"])
    assert result.exit_code != 0


def test_empty_directory(tmp_path: Path) -> None:
    result = runner.invoke(app, ["scan", str(tmp_path)])
    assert result.exit_code == 0
    assert "No files found" in result.stdout


def test_scan_missing_path_exits_with_code_2(tmp_path: Path) -> None:
    result = runner.invoke(app, ["scan", str(tmp_path / "missing")])
    assert result.exit_code == 2
    assert "does not exist" in result.output


def test_no_args_shows_help() -> None:
    result = runner.invoke(app, [])
    assert "scan" in result.output


# --- Findings and exit codes --------------------------------------------------

TODO, FIXME = "TO" + "DO", "FIX" + "ME"


def _repo(tmp_path: Path, *lines: str) -> Path:
    (tmp_path / "app.py").write_bytes(("\n".join(lines) + "\n").encode())
    return tmp_path


def test_clean_repo_exits_0(sample_repo: Path) -> None:
    result = runner.invoke(app, ["scan", str(sample_repo)])
    assert result.exit_code == 0
    assert "No issues found" in result.stdout
    assert "Findings" not in result.stdout


def test_warning_fails_by_default(tmp_path: Path) -> None:
    result = runner.invoke(app, ["scan", str(_repo(tmp_path, f"# {FIXME}: broken"))])
    assert result.exit_code == 1
    assert "Findings" in result.stdout
    assert "RD002" in result.stdout
    assert "app.py:1" in result.stdout
    assert "1 warning" in result.stdout


def test_info_only_passes_by_default(tmp_path: Path) -> None:
    result = runner.invoke(app, ["scan", str(_repo(tmp_path, f"# {TODO}: later"))])
    assert result.exit_code == 0
    assert "1 info" in result.stdout


def test_fail_on_levels(tmp_path: Path) -> None:
    repo = str(_repo(tmp_path, f"# {TODO}: later", f"# {FIXME}: now"))
    codes = {
        level: runner.invoke(app, ["scan", repo, "--fail-on", level]).exit_code
        for level in ("info", "warning", "error", "never", "WARNING")
    }
    assert codes == {"info": 1, "warning": 1, "error": 0, "never": 0, "WARNING": 1}


def test_invalid_fail_on_is_usage_error(tmp_path: Path) -> None:
    result = runner.invoke(app, ["scan", str(tmp_path), "--fail-on", "sometimes"])
    assert result.exit_code == 2


def test_limit_hides_extra_findings(tmp_path: Path) -> None:
    repo = str(_repo(tmp_path, *(f"# {TODO}: item {i}" for i in range(5))))
    out = runner.invoke(app, ["scan", repo, "--limit", "2"]).stdout
    assert "item 0" in out
    assert "item 4" not in out
    assert "and 3 more" in out

    out = runner.invoke(app, ["scan", repo, "--limit", "0"]).stdout
    assert "item 4" in out
    assert "more" not in out


# --- Report formats -------------------------------------------------------------


def test_json_to_stdout_is_pure_json(tmp_path: Path) -> None:
    import json

    result = runner.invoke(app, ["scan", str(_repo(tmp_path, f"# {TODO}: x")), "-f", "json"])
    data = json.loads(result.stdout)
    assert data["generator"]["author"] == "daamles"
    assert data["summary"]["findings"]["info"] == 1


def test_markdown_to_stdout(tmp_path: Path) -> None:
    out = runner.invoke(app, ["scan", str(_repo(tmp_path, "x = 1")), "--format", "markdown"]).stdout
    assert out.startswith("<!-- repodoctor: ignore-file")
    assert "made by daamles" in out


def test_output_file_format_from_extension(tmp_path: Path) -> None:
    repo = (
        _repo(tmp_path / "repo", f"# {FIXME}: x") if (tmp_path / "repo").mkdir() is None else None
    )
    assert repo is not None
    report = tmp_path / "out" / "report.md"
    result = runner.invoke(app, ["scan", str(repo), "-o", str(report)])

    assert result.exit_code == 1  # still fails on the warning
    assert report.read_text(encoding="utf-8").startswith("<!-- repodoctor: ignore-file")
    assert "report written to" in result.stdout
    assert "Findings" in result.stdout  # terminal report is still shown


def test_output_json_with_explicit_format(tmp_path: Path) -> None:
    import json

    (tmp_path / "repo").mkdir()
    repo = _repo(tmp_path / "repo", "x = 1")
    report = tmp_path / "r.txt"
    result = runner.invoke(app, ["scan", str(repo), "-f", "json", "-o", str(report)])

    assert result.exit_code == 0
    assert json.loads(report.read_text(encoding="utf-8"))["summary"]["files"] == 1
    assert result.stdout == ""


def test_unknown_output_extension_is_error(tmp_path: Path) -> None:
    result = runner.invoke(app, ["scan", str(tmp_path), "-o", str(tmp_path / "r.txt")])
    assert result.exit_code == 2
    assert "use .json or .md" in result.output


def test_version_shows_credit() -> None:
    assert "made by daamles" in runner.invoke(app, ["--version"]).stdout


def test_header_shows_credit(sample_repo: Path) -> None:
    assert "made by daamles" in runner.invoke(app, ["scan", str(sample_repo)]).stdout


def test_rules_command() -> None:
    out = runner.invoke(app, ["rules"]).stdout
    for rule in ("RD001", "RD002", "RD003", "RD004", "RD005"):
        assert rule in out
    assert "repodoctor: ignore" in out


def test_mcp_rejects_missing_root(tmp_path: Path) -> None:
    result = runner.invoke(app, ["mcp", "--root", str(tmp_path / "nope")])
    assert result.exit_code == 2


# --- Legacy code pages (Windows CI logs, redirected output) -----------------------


def _run_redirected(*args: str) -> subprocess.CompletedProcess[bytes]:
    """Run the CLI in a subprocess whose stdout is a pipe using cp1252,
    exactly like a Windows CI log or ``repodoctor scan . > out.txt``."""
    src = str(Path(__file__).resolve().parents[1] / "src")
    env = {**os.environ, "PYTHONIOENCODING": "cp1252"}
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [src, env.get("PYTHONPATH")]))
    env.pop("PYTHONUTF8", None)
    return subprocess.run(
        [sys.executable, "-m", "repodoctor", *args], capture_output=True, env=env, timeout=60
    )


@pytest.mark.parametrize("extra", [[], ["-f", "markdown"], ["-f", "json"]])
def test_redirected_output_on_legacy_code_page_does_not_crash(
    sample_repo: Path, extra: list[str]
) -> None:
    proc = _run_redirected("scan", str(sample_repo), *extra)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    assert b"UnicodeEncodeError" not in proc.stderr
    assert b"made by daamles" in proc.stdout or extra == ["-f", "json"]


def test_version_on_legacy_code_page() -> None:
    proc = _run_redirected("--version")
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
