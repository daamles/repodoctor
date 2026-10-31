"""Small, dependency-free text helpers shared by the UI and the reporters."""

from __future__ import annotations


def human_size(num: int) -> str:
    """Format a byte count, e.g. ``1.5 KB``."""
    size = float(num)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    raise AssertionError("unreachable")


#: Nouns that never take an "s" (``3 info``, not ``3 infos``).
UNCOUNTABLE = frozenset({"info"})


def plural(count: int, noun: str) -> str:
    """``1 file`` / ``3 files`` / ``3 info``."""
    suffix = "" if count == 1 or noun in UNCOUNTABLE else "s"
    return f"{count} {noun}{suffix}"
