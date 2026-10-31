"""Terminal rendering with Rich.

Everything here only *formats* a :class:`ScanResult`; it never scans. Each
function takes the console to write to, so tests can capture the output.
"""

from __future__ import annotations

from rich import box
from rich.console import Console, Group
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from repodoctor import CREDIT, __version__
from repodoctor.formatting import human_size, plural
from repodoctor.languages import Language
from repodoctor.models import Finding, ScanResult, Severity

__all__ = [
    "findings_table",
    "human_size",
    "language_table",
    "plural",
    "render_header",
    "render_scan",
    "share_bar",
    "summary_line",
    "verdict_line",
]

ACCENT = "cyan"
BAR_WIDTH = 20

SEVERITY_STYLES: dict[Severity, str] = {
    Severity.ERROR: "bold red",
    Severity.WARNING: "bold yellow",
    Severity.INFO: "bold blue",
}

SEVERITY_LABELS: dict[Severity, str] = {
    Severity.ERROR: "ERROR",
    Severity.WARNING: "WARN ",
    Severity.INFO: "INFO ",
}

LANGUAGE_STYLES: dict[Language, str] = {
    Language.PYTHON: "bright_blue",
    Language.PHP: "magenta",
    Language.JAVASCRIPT: "yellow",
    Language.OTHER: "grey50",
}


def share_bar(fraction: float, style: str, width: int = BAR_WIDTH) -> Text:
    """Return a horizontal bar filled to ``fraction`` (0..1)."""
    fraction = min(max(fraction, 0.0), 1.0)
    filled = round(fraction * width)
    if fraction > 0 and filled == 0:
        filled = 1  # anything present should be visible
    # Different glyphs (not only colours) keep the bar readable without colour.
    bar = Text("━" * filled, style=style)
    bar.append("─" * (width - filled), style="grey35")
    return bar


def render_header(result: ScanResult, out: Console) -> None:
    """Print the title panel with the scan target and mode."""
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="bold")
    grid.add_column()
    grid.add_row("Target", Text(str(result.root), style=ACCENT))

    mode = Text("read-only", style="green")
    mode.append(" · ", style="dim")
    if result.gitignore_enabled:
        mode.append(".gitignore respected", style="green")
    else:
        mode.append(".gitignore disabled", style="yellow")
    grid.add_row("Mode", mode)

    if result.ignore_sources:
        grid.add_row("Rules", Text(", ".join(result.ignore_sources), style="dim"))

    out.print(
        Panel(
            grid,
            title=f"[bold]RepoDoctor[/] [dim]v{__version__}[/]",
            title_align="left",
            subtitle=f"[dim italic]{CREDIT}[/]",
            subtitle_align="right",
            border_style=ACCENT,
            box=box.ROUNDED,
            expand=False,
            padding=(0, 1),
        )
    )


def language_table(result: ScanResult) -> Table:
    """Build the per-language breakdown table."""
    table = Table(
        title="Languages",
        title_style="bold",
        title_justify="left",
        box=box.SIMPLE_HEAD,
        header_style="bold dim",
        show_footer=True,
        footer_style="bold",
        pad_edge=False,
    )
    total_files = result.total_files
    table.add_column("Language", footer="Total")
    table.add_column("Files", justify="right", footer=str(total_files))
    table.add_column("Size", justify="right", footer=human_size(result.total_bytes))
    table.add_column("Share", footer="")

    sizes = result.language_bytes()
    for language, count in result.language_counts().items():
        style = LANGUAGE_STYLES[language]
        fraction = count / total_files if total_files else 0.0
        share = share_bar(fraction, style)
        share.append(f" {fraction:6.1%}", style="dim")
        table.add_row(
            Text(language.label, style=style),
            str(count),
            human_size(sizes.get(language, 0)),
            share,
        )
    return table


def largest_files_table(result: ScanResult, top: int) -> Table | None:
    """Build the "largest files" table, or ``None`` if there is nothing to show."""
    files = result.largest(top)
    if not files:
        return None
    table = Table(
        title="Largest files",
        title_style="bold",
        title_justify="left",
        box=box.SIMPLE_HEAD,
        header_style="bold dim",
        pad_edge=False,
    )
    table.add_column("#", justify="right", style="dim")
    table.add_column("Path", overflow="fold")
    table.add_column("Size", justify="right")
    for index, info in enumerate(files, start=1):
        table.add_row(
            str(index),
            Text(info.path, style=LANGUAGE_STYLES[info.language]),
            human_size(info.size_bytes),
        )
    return table


def severity_badge(severity: Severity) -> Text:
    """Coloured, fixed-width label such as ``WARN``."""
    return Text(SEVERITY_LABELS[severity], style=SEVERITY_STYLES[severity])


def findings_table(findings: list[Finding]) -> Table:
    """Build the findings table (expects findings already sorted)."""
    table = Table(
        title="Findings",
        title_style="bold",
        title_justify="left",
        box=box.SIMPLE_HEAD,
        header_style="bold dim",
        pad_edge=False,
    )
    table.add_column("Level", no_wrap=True)
    table.add_column("Rule", no_wrap=True)
    table.add_column("Location", overflow="fold", style=ACCENT)
    table.add_column("Message", overflow="fold")
    for finding in findings:
        rule = Text(finding.rule_id, style="bold")
        rule.append(f" {finding.rule_name}", style="dim")
        table.add_row(severity_badge(finding.severity), rule, finding.location, finding.message)
    return table


def summary_line(result: ScanResult) -> Text:
    """One-line summary of what was scanned and what was left out."""
    line = Text("• ", style="dim")
    line.append(f"Scanned {result.total_files} files", style="bold")
    line.append(f" ({human_size(result.total_bytes)}) in {result.duration_seconds:.2f}s")

    details: list[str] = []
    if result.skipped_dirs:
        details.append(f"{plural(result.skipped_dirs, 'dir')} pruned")
    ignored = [
        plural(n, noun)
        for n, noun in ((result.ignored_files, "file"), (result.ignored_dirs, "dir"))
        if n
    ]
    if ignored:
        details.append(f"{' + '.join(ignored)} ignored by .gitignore")
    if result.unreadable_files:
        details.append(f"{result.unreadable_files} binary/unreadable")
    if result.suppressed_findings:
        details.append(f"{result.suppressed_findings} suppressed")
    if details:
        line.append(" · " + " · ".join(details), style="dim")
    return line


def verdict_line(result: ScanResult) -> Text:
    """Final status: either "no issues" or a count per severity."""
    if not result.findings:
        return Text("✔ No issues found", style="bold green")
    counts = result.severity_counts()
    worst = next(s for s, n in counts.items() if n)
    line = Text("✖ " if worst is Severity.ERROR else "▲ ", style=SEVERITY_STYLES[worst])
    parts = [Text(plural(n, s.value), style=SEVERITY_STYLES[s]) for s, n in counts.items() if n]
    line.append(Text(" · ").join(parts))
    return line


def render_scan(result: ScanResult, out: Console, top: int = 5, limit: int = 50) -> None:
    """Print the full scan report.

    Args:
        result: The scan to render.
        out: Console to write to.
        top: How many of the largest files to list; ``0`` hides the section.
        limit: Maximum findings to list; ``0`` shows all.
    """
    render_header(result, out)
    out.print()

    if result.total_files == 0:
        out.print("[yellow]No files found.[/] Check the path or your ignore rules.")
        return

    sections: list[Table] = [language_table(result)]
    if top > 0 and (largest := largest_files_table(result, top)) is not None:
        sections.append(largest)
    if result.findings:
        shown = result.findings if limit == 0 else result.findings[:limit]
        sections.append(findings_table(shown))
    out.print(Group(*sections))

    hidden = len(result.findings) - (len(result.findings) if limit == 0 else limit)
    if hidden > 0:
        out.print(f"[dim]… and {hidden} more. Use --limit 0 to show all.[/]")
    out.print(summary_line(result))
    out.print(verdict_line(result))
