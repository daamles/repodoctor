"""Core data models shared by the scanner, reporters, CLI and MCP server.

Models are plain dataclasses with no filesystem access, which keeps them
trivially serialisable and easy to test.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

from repodoctor.languages import Language


class Severity(StrEnum):
    """How serious a finding is. Ordered: ``INFO < WARNING < ERROR``."""

    INFO = "info"
    WARNING = "warning"
    ERROR = "error"

    @property
    def rank(self) -> int:
        """Numeric order for sorting and thresholds (higher is worse)."""
        return _SEVERITY_RANK[self]


_SEVERITY_RANK: dict[Severity, int] = {
    Severity.INFO: 0,
    Severity.WARNING: 1,
    Severity.ERROR: 2,
}


@dataclass(frozen=True, slots=True)
class Finding:
    """A single problem reported by a check.

    Attributes:
        rule_id: Stable identifier such as ``RD002``; safe to filter on.
        rule_name: Short human slug such as ``todo-comment``.
        severity: How serious the finding is.
        path: File path relative to the scan root, ``/``-separated.
        message: One-line explanation shown to the user.
        line: 1-based line number, or ``None`` for whole-file findings.
    """

    rule_id: str
    rule_name: str
    severity: Severity
    path: str
    message: str
    line: int | None = None

    @property
    def location(self) -> str:
        """``path:line`` or just ``path`` for whole-file findings."""
        return f"{self.path}:{self.line}" if self.line is not None else self.path

    def sort_key(self) -> tuple[int, str, int, str]:
        """Worst first, then by path, line and rule."""
        return (-self.severity.rank, self.path, self.line or 0, self.rule_id)


@dataclass(frozen=True, slots=True)
class FileInfo:
    """A single file discovered during a scan.

    Attributes:
        path: Path relative to the scan root, always using forward slashes.
        size_bytes: File size on disk.
        language: Detected language, or ``Language.OTHER``.
    """

    path: str
    size_bytes: int
    language: Language


@dataclass(slots=True)
class ScanResult:
    """The outcome of scanning one repository.

    Attributes:
        root: Absolute path that was scanned.
        files: Every file included in the scan, in walk order.
        skipped_dirs: Directories pruned by the built-in exclusion list.
        ignored_dirs: Directories excluded by ignore rules.
        ignored_files: Files excluded by ignore rules.
        gitignore_enabled: Whether ignore rules were applied.
        ignore_sources: Ignore files that were loaded, relative to the root.
        duration_seconds: Wall-clock time the scan took.
        findings: Problems reported by checks, sorted worst first.
        unreadable_files: Files whose content was not inspected (binary,
            too large to read, or unreadable).
        suppressed_findings: Findings hidden by ``repodoctor: ignore`` comments.
    """

    root: Path
    files: list[FileInfo] = field(default_factory=list)
    skipped_dirs: int = 0
    ignored_dirs: int = 0
    ignored_files: int = 0
    gitignore_enabled: bool = True
    ignore_sources: list[str] = field(default_factory=list)
    duration_seconds: float = 0.0
    findings: list[Finding] = field(default_factory=list)
    unreadable_files: int = 0
    suppressed_findings: int = 0

    def severity_counts(self) -> dict[Severity, int]:
        """Return the number of findings per severity, worst first, zeros included."""
        counts = Counter(f.severity for f in self.findings)
        return {s: counts.get(s, 0) for s in sorted(Severity, key=lambda s: -s.rank)}

    def has_findings_at_least(self, threshold: Severity) -> bool:
        """Return whether any finding is at or above ``threshold``."""
        return any(f.severity.rank >= threshold.rank for f in self.findings)

    @property
    def total_files(self) -> int:
        """Number of files included in the scan."""
        return len(self.files)

    @property
    def total_bytes(self) -> int:
        """Combined size of all scanned files."""
        return sum(f.size_bytes for f in self.files)

    def language_counts(self) -> dict[Language, int]:
        """Return file counts per language, most common first."""
        return dict(Counter(f.language for f in self.files).most_common())

    def language_bytes(self) -> dict[Language, int]:
        """Return total bytes per language."""
        totals: Counter[Language] = Counter()
        for f in self.files:
            totals[f.language] += f.size_bytes
        return dict(totals)

    def largest(self, n: int = 5) -> list[FileInfo]:
        """Return the ``n`` largest files, biggest first (ties by path)."""
        return sorted(self.files, key=lambda f: (-f.size_bytes, f.path))[: max(n, 0)]
