"""Integration tests for analyze(): walk + checks together."""

from __future__ import annotations

from pathlib import Path

from repodoctor.checks import CheckConfig
from repodoctor.models import Severity
from repodoctor.scanner import analyze

TODO, FIXME = "TO" + "DO", "FIX" + "ME"


def make(root: Path, files: dict[str, bytes]) -> Path:
    for rel, data in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return root


def test_findings_are_collected_and_sorted(tmp_path: Path) -> None:
    make(
        tmp_path,
        {
            "b.py": f"# {TODO}: later\n".encode(),
            "a.js": f"// {FIXME}: now\n".encode(),
            "c.py": b"ok = True\n",
        },
    )
    result = analyze(tmp_path)

    assert [(f.severity, f.location) for f in result.findings] == [
        (Severity.WARNING, "a.js:1"),
        (Severity.INFO, "b.py:1"),
    ]
    assert result.severity_counts() == {
        Severity.ERROR: 0,
        Severity.WARNING: 1,
        Severity.INFO: 1,
    }
    assert result.has_findings_at_least(Severity.WARNING)
    assert not result.has_findings_at_least(Severity.ERROR)


def test_ignored_files_are_not_checked(tmp_path: Path) -> None:
    make(tmp_path, {".gitignore": b"scratch.py\n", "scratch.py": f"# {FIXME}: x\n".encode()})
    assert analyze(tmp_path).findings == []
    assert len(analyze(tmp_path, use_gitignore=False).findings) == 1


def test_config_thresholds_are_used(tmp_path: Path) -> None:
    make(tmp_path, {"a.py": b"x" * 50 + b"\n"})
    assert analyze(tmp_path).findings == []
    [finding] = analyze(tmp_path, config=CheckConfig(max_line_length=10)).findings
    assert finding.rule_name == "long-line"


def test_unreadable_files_are_counted(tmp_path: Path) -> None:
    make(tmp_path, {"img.png": b"\x89PNG\x00\x00", "a.py": b"x = 1\n"})
    assert analyze(tmp_path).unreadable_files == 1


def test_analyze_is_read_only_and_never_executes(tmp_path: Path) -> None:
    marker = tmp_path / "PWNED"
    make(
        tmp_path,
        {
            "evil.py": f"open({str(marker)!r}, 'w').write('x')  # {TODO}: x\n".encode(),
            "evil.php": b"<?php file_put_contents('PWNED', 'x'); ?>\n",
            "evil.js": b"require('fs').writeFileSync('PWNED', 'x')\n",
        },
    )
    before = {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in tmp_path.rglob("*")}
    analyze(tmp_path)
    after = {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in tmp_path.rglob("*")}

    assert not marker.exists()
    assert before == after
