"""Unit tests for each built-in check."""

from __future__ import annotations

from pathlib import Path

import pytest

from repodoctor.checks import (
    CheckConfig,
    FileContext,
    LargeFileCheck,
    LongFileCheck,
    LongLineCheck,
    TodoCheck,
)
from repodoctor.languages import detect_language
from repodoctor.models import FileInfo, Finding, Severity

# Built by concatenation so RepoDoctor scanning this repo does not flag its own tests.
TODO, FIXME, HACK, XXX = "TO" + "DO", "FIX" + "ME", "HA" + "CK", "XX" + "X"


def context(tmp_path: Path, name: str, content: str | bytes, **config: int) -> FileContext:
    data = content.encode("utf-8") if isinstance(content, str) else content
    target = tmp_path / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    info = FileInfo(path=name, size_bytes=len(data), language=detect_language(name))
    return FileContext(tmp_path, info, CheckConfig(**config))


def run(check: object, ctx: FileContext) -> list[Finding]:
    return list(check.check(ctx))  # type: ignore[attr-defined]


# --- RD001 large-file -------------------------------------------------------


def test_large_file_over_limit(tmp_path: Path) -> None:
    ctx = context(tmp_path, "data.bin", b"\x00" * 2048, large_file_bytes=1024)
    [finding] = run(LargeFileCheck(), ctx)
    assert finding.rule_id == "RD001"
    assert finding.severity is Severity.WARNING
    assert finding.line is None


def test_large_file_at_limit_is_fine(tmp_path: Path) -> None:
    ctx = context(tmp_path, "data.bin", b"x" * 1024, large_file_bytes=1024)
    assert run(LargeFileCheck(), ctx) == []


def test_large_file_never_reads_content(tmp_path: Path) -> None:
    ctx = context(tmp_path, "data.bin", b"x" * 2048, large_file_bytes=1024)
    run(LargeFileCheck(), ctx)
    assert "text" not in ctx.__dict__  # cached_property was never evaluated


# --- RD002 todo-comment -----------------------------------------------------


@pytest.mark.parametrize(
    ("line", "message", "severity"),
    [
        (f"x = 1  # {TODO}: handle errors", f"{TODO}: handle errors", Severity.INFO),
        (f"// {FIXME} broken on Windows", f"{FIXME}: broken on Windows", Severity.WARNING),
        (f"/* {HACK}(omer): temporary */", f"{HACK}: temporary", Severity.WARNING),
        (f"# {XXX}", XXX, Severity.INFO),
        (f"   * {TODO}: inside a block comment", f"{TODO}: inside a block comment", Severity.INFO),
        (f"<!-- {TODO}: footer -->", f"{TODO}: footer", Severity.INFO),
        (f"//{TODO}: no space after slashes", f"{TODO}: no space after slashes", Severity.INFO),
        (f"/*{FIXME}*/", FIXME, Severity.WARNING),
    ],
)
def test_markers_in_comments(tmp_path: Path, line: str, message: str, severity: Severity) -> None:
    ctx = context(tmp_path, "app.js", f"let a = 1;\n{line}\n")
    [finding] = run(TodoCheck(), ctx)
    assert finding.message == message
    assert finding.severity is severity
    assert finding.line == 2
    assert finding.location == "app.js:2"


@pytest.mark.parametrize(
    "line",
    [
        f'label = "{TODO}: not a comment"',  # inside a string, no comment opener
        "todo_list = []",  # lower case
        "# debugger and DEBUG mode",  # substring of another word
        f"# {FIXME}/{HACK} notes",  # not followed by ':' / space / end
        f"# {TODO}S are tracked elsewhere",  # part of a longer word
    ],
)
def test_non_markers_in_source(tmp_path: Path, line: str) -> None:
    ctx = context(tmp_path, "app.py", line + "\n")
    assert run(TodoCheck(), ctx) == []


def test_markdown_markers_need_no_comment(tmp_path: Path) -> None:
    ctx = context(tmp_path, "NOTES.md", f"- {TODO}: write docs\n")
    [finding] = run(TodoCheck(), ctx)
    assert finding.message == f"{TODO}: write docs"


def test_long_note_is_truncated(tmp_path: Path) -> None:
    ctx = context(tmp_path, "a.py", f"# {TODO}: " + "word " * 40 + "\n")
    [finding] = run(TodoCheck(), ctx)
    assert finding.message.endswith("…")
    assert len(finding.message) <= len(TODO) + 2 + 80


def test_minified_and_binary_files_are_skipped(tmp_path: Path) -> None:
    assert run(TodoCheck(), context(tmp_path, "lib.min.js", f"/* {TODO}: x */")) == []
    assert run(TodoCheck(), context(tmp_path, "b.py", f"# {TODO}: x\x00".encode())) == []


# --- RD003 long-line --------------------------------------------------------


def test_long_lines_reported_once_per_file(tmp_path: Path) -> None:
    content = "ok\n" + "a" * 30 + "\nfine\n" + "b" * 25 + "\n"
    ctx = context(tmp_path, "m.py", content, max_line_length=20)
    [finding] = run(LongLineCheck(), ctx)
    assert finding.rule_id == "RD003"
    assert finding.line == 2
    assert finding.message.startswith("2 lines exceed 20 characters")


def test_long_line_singular_message(tmp_path: Path) -> None:
    ctx = context(tmp_path, "m.php", "x" * 21 + "\n", max_line_length=20)
    [finding] = run(LongLineCheck(), ctx)
    assert finding.message.startswith("1 line exceeds")


def test_long_lines_ignored_outside_source(tmp_path: Path) -> None:
    for name in ("README.md", "bundle.min.js"):
        ctx = context(tmp_path, name, "x" * 500, max_line_length=20)
        assert run(LongLineCheck(), ctx) == []


def test_crlf_does_not_count_towards_length(tmp_path: Path) -> None:
    ctx = context(tmp_path, "w.py", "x" * 20 + "\r\n", max_line_length=20)
    assert run(LongLineCheck(), ctx) == []


# --- RD004 long-file --------------------------------------------------------


def test_long_file(tmp_path: Path) -> None:
    ctx = context(tmp_path, "big.py", "x = 1\n" * 11, max_file_lines=10)
    [finding] = run(LongFileCheck(), ctx)
    assert finding.rule_id == "RD004"
    assert "11 lines" in finding.message


def test_long_file_at_limit_and_non_source(tmp_path: Path) -> None:
    assert run(LongFileCheck(), context(tmp_path, "a.py", "x\n" * 10, max_file_lines=10)) == []
    assert run(LongFileCheck(), context(tmp_path, "a.txt", "x\n" * 50, max_file_lines=10)) == []


# --- Shared context ---------------------------------------------------------


def test_context_reads_file_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import repodoctor.checks.base as base

    calls: list[Path] = []
    real = base.read_text

    def counting(path: Path, max_bytes: int) -> str | None:
        calls.append(path)
        return real(path, max_bytes)

    monkeypatch.setattr(base, "read_text", counting)
    ctx = context(tmp_path, "a.py", f"# {TODO}: x\n" + "y" * 200 + "\n")
    for check in (TodoCheck(), LongLineCheck(), LongFileCheck()):
        run(check, ctx)
    assert len(calls) == 1


def test_unreadable_flag(tmp_path: Path) -> None:
    ctx = context(tmp_path, "blob.py", b"\x00\x01")
    assert ctx.text is None
    assert ctx.unreadable
