"""Command-line interface.

The CLI is a thin layer over importable modules: it parses arguments, calls
:func:`repodoctor.scanner.analyze`, and hands the result to :mod:`repodoctor.ui`
(terminal) or :mod:`repodoctor.reporters` (JSON / Markdown).

Exit codes for ``scan``:
    0: Scan completed; no findings at or above ``--fail-on``.
    1: Scan completed; findings at or above ``--fail-on`` exist.
    2: The scan could not run (bad path, invalid option, unwritable output).
"""

from __future__ import annotations

import contextlib
import sys
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer
from rich import box
from rich.console import Console
from rich.table import Table

from repodoctor import CREDIT, __version__
from repodoctor.checks import DEFAULT_CHECKS
from repodoctor.models import Severity
from repodoctor.reporters import ReportFormat, format_from_path, render
from repodoctor.scanner import analyze
from repodoctor.ui import render_scan
from repodoctor.walker import ScanError

app = typer.Typer(
    name="repodoctor",
    help=f"Read-only repository health scanner · {CREDIT}",
    no_args_is_help=True,
    add_completion=False,
    rich_markup_mode="rich",
)

console = Console()
err_console = Console(stderr=True)

EXIT_OK = 0
EXIT_FINDINGS = 1
EXIT_ERROR = 2


class FailOn(StrEnum):
    """Lowest severity that makes ``scan`` exit with code 1."""

    ERROR = "error"
    WARNING = "warning"
    INFO = "info"
    NEVER = "never"

    def threshold(self) -> Severity | None:
        """The matching :class:`Severity`, or ``None`` for ``never``."""
        return None if self is FailOn.NEVER else Severity(self.value)


class OutputFormat(StrEnum):
    """What ``scan`` prints or writes."""

    TEXT = "text"
    JSON = "json"
    MARKDOWN = "markdown"


def ensure_utf8_streams() -> None:
    """Make stdout/stderr UTF-8 when they would otherwise use a legacy code page.

    On Windows, output that is redirected (to a file, a pipe or a CI log) uses
    the ANSI code page such as cp1252, which cannot encode the box-drawing and
    symbol characters in the report and would crash with UnicodeEncodeError.
    Interactive consoles are left alone: Rich writes to them via the Unicode
    console API. ``errors="replace"`` guarantees output never crashes.
    """
    for stream in (sys.stdout, sys.stderr):
        encoding = (getattr(stream, "encoding", None) or "").lower().replace("-", "")
        reconfigure = getattr(stream, "reconfigure", None)
        if encoding != "utf8" and reconfigure is not None:
            # A stream that cannot be reconfigured is left as it is.
            with contextlib.suppress(ValueError, OSError):
                reconfigure(encoding="utf-8", errors="replace")


def _version_callback(value: bool) -> None:
    ensure_utf8_streams()
    if value:
        console.print(f"repodoctor {__version__} · {CREDIT}")
        raise typer.Exit()


def _fail(message: str) -> typer.Exit:
    err_console.print(f"[bold red]✖ Error:[/] {message}")
    return typer.Exit(code=EXIT_ERROR)


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            "-V",
            callback=_version_callback,
            is_eager=True,
            help="Show version and exit.",
        ),
    ] = False,
) -> None:
    """RepoDoctor analyses a project [bold]without executing or modifying it[/]."""
    ensure_utf8_streams()


@app.command("scan")
def scan_command(
    path: Annotated[
        Path,
        typer.Argument(help="Directory to scan.", show_default=True),
    ] = Path("."),
    output_format: Annotated[
        OutputFormat,
        typer.Option(
            "--format",
            "-f",
            case_sensitive=False,
            help="text (terminal), json or markdown. JSON/Markdown go to stdout "
            "unless --output is given.",
        ),
    ] = OutputFormat.TEXT,
    output: Annotated[
        Path | None,
        typer.Option(
            "--output",
            "-o",
            dir_okay=False,
            help="Write a JSON (.json) or Markdown (.md) report to this file.",
        ),
    ] = None,
    no_gitignore: Annotated[
        bool,
        typer.Option("--no-gitignore", help="Scan files even if .gitignore excludes them."),
    ] = False,
    top: Annotated[
        int,
        typer.Option("--top", "-t", min=0, help="Number of largest files to list (0 hides)."),
    ] = 5,
    limit: Annotated[
        int,
        typer.Option("--limit", "-l", min=0, help="Maximum findings to list (0 shows all)."),
    ] = 50,
    fail_on: Annotated[
        FailOn,
        typer.Option(
            "--fail-on",
            case_sensitive=False,
            help="Exit with code 1 when a finding at or above this level exists.",
        ),
    ] = FailOn.WARNING,
) -> None:
    """Scan a repository and report problems."""
    report_format = _resolve_report_format(output_format, output)

    try:
        # The spinner goes to stderr so stdout stays clean for JSON piping.
        with err_console.status("[cyan]Scanning…[/]", spinner="dots"):
            result = analyze(path, use_gitignore=not no_gitignore)
    except ScanError as exc:
        raise _fail(str(exc)) from exc

    if output is not None:
        assert report_format is not None
        try:
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(render(result, report_format), encoding="utf-8")
        except OSError as exc:
            raise _fail(f"Cannot write report to {output}: {exc}") from exc

    if output_format is OutputFormat.TEXT:
        render_scan(result, console, top=top, limit=limit)
        if output is not None:
            console.print(f"[green]✔[/] {report_format} report written to [cyan]{output}[/]")
    elif output is None:
        assert report_format is not None
        sys.stdout.write(render(result, report_format))
        sys.stdout.flush()
    else:
        err_console.print(f"[green]✔[/] {report_format} report written to [cyan]{output}[/]")

    threshold = fail_on.threshold()
    if threshold is not None and result.has_findings_at_least(threshold):
        raise typer.Exit(code=EXIT_FINDINGS)


def _resolve_report_format(output_format: OutputFormat, output: Path | None) -> ReportFormat | None:
    """Decide which report file format to produce, if any."""
    if output_format is not OutputFormat.TEXT:
        return ReportFormat(output_format.value)
    if output is None:
        return None
    guessed = format_from_path(output)
    if guessed is None:
        raise _fail(f"Cannot tell the report format from '{output.name}'; use .json or .md")
    return guessed


@app.command("rules")
def rules_command() -> None:
    """List the rules RepoDoctor checks."""
    table = Table(box=box.SIMPLE_HEAD, header_style="bold dim", pad_edge=False)
    table.add_column("ID", style="bold")
    table.add_column("Name", style="cyan")
    table.add_column("Description")
    for check in DEFAULT_CHECKS:
        table.add_row(check.rule_id, check.rule_name, check.description)
    console.print(table)
    console.print(
        "[dim]Suppress a line with a [bold]repodoctor: ignore[/bold] comment, "
        "or a whole file with [bold]repodoctor: ignore-file[/bold] in its first lines.[/]"
    )


@app.command("mcp")
def mcp_command(
    roots: Annotated[
        list[Path] | None,
        typer.Option(
            "--root",
            "-r",
            file_okay=False,
            help="Directory the MCP tools may scan (repeatable). Defaults to the "
            "current directory.",
        ),
    ] = None,
) -> None:
    """Run the read-only MCP server over stdio (for Claude and other MCP clients)."""
    from repodoctor.mcp_server import MissingMCPDependencyError, run

    allowed = roots or [Path.cwd()]
    missing = [r for r in allowed if not r.is_dir()]
    if missing:
        raise _fail(f"Not a directory: {missing[0]}")

    # stdout carries the MCP protocol, so diagnostics must go to stderr only.
    err_console.print(
        f"[cyan]RepoDoctor MCP server[/] v{__version__} · allowed roots: "
        + ", ".join(str(r.resolve()) for r in allowed)
    )
    try:
        run(allowed)
    except MissingMCPDependencyError as exc:
        raise _fail(str(exc)) from exc
