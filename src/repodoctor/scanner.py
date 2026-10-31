"""High-level entry point: walk a repository, then run checks on every file.

This is the function the CLI and the MCP server call. It composes the two
lower layers: :func:`repodoctor.walker.scan` decides *which* files to look at;
:mod:`repodoctor.checks` decides *what is wrong* with them.

Inline suppression:

* ``repodoctor: ignore`` anywhere on a line hides findings on that line.
* ``repodoctor: ignore-file`` in the first few lines skips the whole file.
"""

from __future__ import annotations

import re
import time
from collections.abc import Sequence
from pathlib import Path

from repodoctor.checks import DEFAULT_CHECKS, Check, CheckConfig, FileContext
from repodoctor.models import Finding, ScanResult
from repodoctor.walker import scan

_IGNORE_LINE_RE = re.compile(r"repodoctor:\s*ignore(?![-\w])")
_IGNORE_FILE_RE = re.compile(r"repodoctor:\s*ignore-file\b")

#: How many leading lines are searched for the file-level marker.
IGNORE_FILE_HEADER_LINES = 5


def analyze(
    root: str | Path,
    *,
    use_gitignore: bool = True,
    config: CheckConfig | None = None,
    checks: Sequence[Check] = DEFAULT_CHECKS,
) -> ScanResult:
    """Scan ``root`` and run ``checks`` on each included file.

    Args:
        root: Directory to analyse.
        use_gitignore: Apply ``.gitignore`` rules when selecting files.
        config: Check thresholds; defaults to :class:`CheckConfig`.
        checks: Checks to run, in order.

    Returns:
        The inventory from :func:`~repodoctor.walker.scan` with ``findings``
        (sorted worst first), ``suppressed_findings`` and ``unreadable_files``
        filled in.

    Raises:
        ScanError: If ``root`` is missing or not a directory.
    """
    started = time.perf_counter()
    config = config or CheckConfig()
    result = scan(root, use_gitignore=use_gitignore)

    for info in result.files:
        ctx = FileContext(result.root, info, config)
        if _file_is_ignored(ctx):
            continue
        for check in checks:
            for finding in check.check(ctx):
                if _line_is_ignored(ctx, finding):
                    result.suppressed_findings += 1
                else:
                    result.findings.append(finding)
        if ctx.unreadable:
            result.unreadable_files += 1

    result.findings.sort(key=lambda f: f.sort_key())
    result.duration_seconds = time.perf_counter() - started
    return result


def _file_is_ignored(ctx: FileContext) -> bool:
    lines = ctx.lines
    if not lines:
        return False
    return any(_IGNORE_FILE_RE.search(line) for line in lines[:IGNORE_FILE_HEADER_LINES])


def _line_is_ignored(ctx: FileContext, finding: Finding) -> bool:
    lines = ctx.lines
    if finding.line is None or not lines or finding.line > len(lines):
        return False
    return _IGNORE_LINE_RE.search(lines[finding.line - 1]) is not None
