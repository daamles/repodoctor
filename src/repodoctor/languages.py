"""Language detection based on file names and extensions.

Detection is deliberately extension-based: it is fast, deterministic and never
requires reading (let alone executing) file contents.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import PurePath


class Language(StrEnum):
    """Languages RepoDoctor understands. ``OTHER`` covers everything else."""

    PYTHON = "python"
    PHP = "php"
    JAVASCRIPT = "javascript"
    OTHER = "other"

    @property
    def label(self) -> str:
        """Human-friendly name for display."""
        return _LABELS[self]


_LABELS: dict[Language, str] = {
    Language.PYTHON: "Python",
    Language.PHP: "PHP",
    Language.JAVASCRIPT: "JavaScript",
    Language.OTHER: "Other",
}

_EXTENSIONS: dict[str, Language] = {
    ".py": Language.PYTHON,
    ".pyi": Language.PYTHON,
    ".pyw": Language.PYTHON,
    ".php": Language.PHP,
    ".phtml": Language.PHP,
    ".js": Language.JAVASCRIPT,
    ".mjs": Language.JAVASCRIPT,
    ".cjs": Language.JAVASCRIPT,
    ".jsx": Language.JAVASCRIPT,
}


def detect_language(path: str | PurePath) -> Language:
    """Return the language of ``path`` judged by its extension.

    Matching is case-insensitive so ``App.JS`` is still JavaScript.

    Args:
        path: A file path or file name.

    Returns:
        The detected :class:`Language`, or ``Language.OTHER``.
    """
    suffix = PurePath(path).suffix.lower()
    return _EXTENSIONS.get(suffix, Language.OTHER)
