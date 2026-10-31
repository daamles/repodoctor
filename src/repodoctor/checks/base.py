"""Building blocks shared by all checks.

A check is a small class with a stable ``rule_id`` and a ``check`` method that
yields :class:`~repodoctor.models.Finding` objects for one file. Checks never
touch the filesystem themselves: they receive a :class:`FileContext`, which
reads the file at most once (through :mod:`repodoctor.reader`) and shares the
text between every check.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import ClassVar

from repodoctor.languages import Language
from repodoctor.models import FileInfo, Finding, Severity
from repodoctor.reader import DEFAULT_MAX_READ_BYTES, read_text

MINIFIED_SUFFIXES: tuple[str, ...] = (".min.js", ".min.mjs", ".min.cjs")


@dataclass(frozen=True, slots=True)
class CheckConfig:
    """Thresholds used by the built-in checks.

    Attributes:
        large_file_bytes: Files above this size get a ``large-file`` warning.
        max_line_length: Source lines longer than this are reported.
        max_file_lines: Source files with more lines than this are reported.
        max_read_bytes: Files above this size are not read at all.
    """

    large_file_bytes: int = 1024 * 1024
    max_line_length: int = 120
    max_file_lines: int = 1000
    max_read_bytes: int = DEFAULT_MAX_READ_BYTES


class FileContext:
    """Everything a check may know about one file.

    The file content is read lazily and cached, so a file nobody needs to
    read is never opened, and a file several checks need is read once.
    """

    def __init__(self, root: Path, info: FileInfo, config: CheckConfig) -> None:
        self.root = root
        self.info = info
        self.config = config
        self.unreadable = False

    @property
    def path(self) -> str:
        """Path relative to the scan root."""
        return self.info.path

    @property
    def is_source(self) -> bool:
        """Whether the file is in a language RepoDoctor understands."""
        return self.info.language is not Language.OTHER

    @property
    def is_minified(self) -> bool:
        """Whether the file looks like generated, minified output."""
        return self.info.path.lower().endswith(MINIFIED_SUFFIXES)

    @cached_property
    def text(self) -> str | None:
        """Decoded file content, or ``None`` if binary, too large or unreadable."""
        content = read_text(self.root / self.info.path, self.config.max_read_bytes)
        self.unreadable = content is None
        return content

    @cached_property
    def lines(self) -> list[str] | None:
        """The text split into lines without line endings, or ``None``."""
        return None if self.text is None else self.text.splitlines()


class Check(ABC):
    """Base class for all checks.

    Subclasses set the three class attributes and implement :meth:`check`.
    """

    rule_id: ClassVar[str]
    rule_name: ClassVar[str]
    description: ClassVar[str]

    @abstractmethod
    def check(self, ctx: FileContext) -> Iterator[Finding]:
        """Yield findings for the file described by ``ctx``."""

    def finding(
        self,
        ctx: FileContext,
        severity: Severity,
        message: str,
        line: int | None = None,
    ) -> Finding:
        """Create a :class:`Finding` attributed to this check."""
        return Finding(
            rule_id=self.rule_id,
            rule_name=self.rule_name,
            severity=severity,
            path=ctx.path,
            message=message,
            line=line,
        )
