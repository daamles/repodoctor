from __future__ import annotations

from pathlib import Path

from rich.console import Console

from repodoctor.languages import Language
from repodoctor.models import FileInfo, ScanResult
from repodoctor.ui import human_size, plural, render_scan, share_bar


def test_plural() -> None:
    assert plural(1, "file") == "1 file"
    assert plural(0, "file") == "0 files"
    assert plural(3, "dir") == "3 dirs"


def test_human_size() -> None:
    assert human_size(0) == "0 B"
    assert human_size(1023) == "1023 B"
    assert human_size(1536) == "1.5 KB"
    assert human_size(5 * 1024 * 1024) == "5.0 MB"


def test_share_bar_width_and_minimum() -> None:
    assert len(share_bar(0.5, "red", width=10).plain) == 10
    assert share_bar(0.0, "red", width=10).plain == "─" * 10
    assert share_bar(0.5, "red", width=10).plain == "━" * 5 + "─" * 5
    # A tiny but non-zero share still shows one coloured segment: the grey
    # remainder starts at index 1 instead of 0.
    tiny = share_bar(0.001, "red", width=10)
    assert tiny.spans[0].start == 1
    assert share_bar(0.0, "red", width=10).spans[0].start == 0


def test_render_scan_lists_largest_first() -> None:
    result = ScanResult(
        root=Path("/repo"),
        files=[
            FileInfo("small.py", 10, Language.PYTHON),
            FileInfo("big.js", 5000, Language.JAVASCRIPT),
            FileInfo("mid.php", 300, Language.PHP),
        ],
    )
    console = Console(record=True, width=100, color_system=None)
    render_scan(result, console, top=2)
    text = console.export_text()

    assert text.index("big.js") < text.index("mid.php")
    assert "small.py" not in text.split("Largest files")[1]
