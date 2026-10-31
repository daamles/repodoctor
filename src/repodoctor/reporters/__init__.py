"""Report renderers: turn a :class:`~repodoctor.models.ScanResult` into text."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from repodoctor.models import ScanResult
from repodoctor.reporters.json_report import build_report, render_json
from repodoctor.reporters.markdown_report import render_markdown


class ReportFormat(StrEnum):
    """File formats RepoDoctor can write."""

    JSON = "json"
    MARKDOWN = "markdown"


_SUFFIXES: dict[str, ReportFormat] = {
    ".json": ReportFormat.JSON,
    ".md": ReportFormat.MARKDOWN,
    ".markdown": ReportFormat.MARKDOWN,
}


def format_from_path(path: Path) -> ReportFormat | None:
    """Guess the report format from a file extension, or ``None``."""
    return _SUFFIXES.get(path.suffix.lower())


def render(result: ScanResult, fmt: ReportFormat) -> str:
    """Render ``result`` in the requested format."""
    if fmt is ReportFormat.JSON:
        return render_json(result)
    return render_markdown(result)


__all__ = [
    "ReportFormat",
    "build_report",
    "format_from_path",
    "render",
    "render_json",
    "render_markdown",
]
