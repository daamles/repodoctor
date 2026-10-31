"""Read-only service layer behind the MCP tools.

Kept free of any MCP dependency so it can be unit-tested directly. It adds two
things on top of :func:`repodoctor.scanner.analyze`:

* **Path confinement.** Every requested path must resolve inside one of the
  allowed roots configured when the server starts. An AI client therefore
  cannot ask RepoDoctor to read arbitrary directories on the machine.
* **A small result cache**, so ``get_report`` and ``list_findings`` can reuse
  the last ``scan_repository`` instead of rescanning.

Nothing here writes to disk.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from repodoctor.models import ScanResult, Severity
from repodoctor.reporters import ReportFormat, render
from repodoctor.reporters.json_report import finding_to_dict, summary_to_dict
from repodoctor.scanner import analyze

#: Upper bound on findings returned by one ``list_findings`` call.
MAX_FINDINGS_PER_CALL = 500

#: Findings included in the ``scan_repository`` preview.
PREVIEW_FINDINGS = 20


class AccessDeniedError(ValueError):
    """Raised when a path resolves outside every allowed root."""


class RepoDoctorService:
    """Scan repositories inside a fixed set of allowed roots.

    Args:
        allowed_roots: Directories that may be scanned (and their children).
            Relative tool paths are resolved against the first one.
    """

    def __init__(self, allowed_roots: Sequence[Path | str]) -> None:
        if not allowed_roots:
            raise ValueError("At least one allowed root is required.")
        self.allowed_roots = [Path(r).expanduser().resolve() for r in allowed_roots]
        self._cache: dict[tuple[Path, bool], ScanResult] = {}

    # -- helpers -----------------------------------------------------------

    def resolve(self, path: str) -> Path:
        """Resolve ``path`` and ensure it lies inside an allowed root.

        Raises:
            AccessDeniedError: If the path escapes every allowed root.
        """
        candidate = Path(path).expanduser()
        if not candidate.is_absolute():
            candidate = self.allowed_roots[0] / candidate
        resolved = candidate.resolve()
        if not any(resolved.is_relative_to(root) for root in self.allowed_roots):
            roots = ", ".join(str(r) for r in self.allowed_roots)
            raise AccessDeniedError(f"Path {resolved} is outside the allowed roots: {roots}")
        return resolved

    def _result(self, path: str, respect_gitignore: bool, refresh: bool) -> ScanResult:
        resolved = self.resolve(path)
        key = (resolved, respect_gitignore)
        if refresh or key not in self._cache:
            self._cache[key] = analyze(resolved, use_gitignore=respect_gitignore)
        return self._cache[key]

    # -- tools ---------------------------------------------------------------

    def scan_repository(self, path: str = ".", respect_gitignore: bool = True) -> dict[str, Any]:
        """Scan a repository (always fresh) and return a summary with a preview.

        Args:
            path: Directory to scan; relative paths use the first allowed root.
            respect_gitignore: Skip files excluded by ``.gitignore``.
        """
        result = self._result(path, respect_gitignore, refresh=True)
        return {
            "root": str(result.root),
            "gitignore_enabled": result.gitignore_enabled,
            "summary": summary_to_dict(result),
            "findings_preview": [finding_to_dict(f) for f in result.findings[:PREVIEW_FINDINGS]],
            "total_findings": len(result.findings),
        }

    def get_report(
        self,
        path: str = ".",
        format: str = "markdown",
        respect_gitignore: bool = True,
        refresh: bool = False,
    ) -> str:
        """Return a full report as Markdown or JSON text.

        Uses the cached scan when available unless ``refresh`` is true.
        """
        try:
            fmt = ReportFormat(format.lower())
        except ValueError as exc:
            raise ValueError("format must be 'markdown' or 'json'") from exc
        return render(self._result(path, respect_gitignore, refresh), fmt)

    def list_findings(
        self,
        path: str = ".",
        min_severity: str = "info",
        rule: str | None = None,
        file: str | None = None,
        limit: int = 100,
        respect_gitignore: bool = True,
        refresh: bool = False,
    ) -> dict[str, Any]:
        """Return findings filtered by severity, rule and file path prefix.

        Args:
            path: Repository to inspect.
            min_severity: Lowest severity to include: ``info``, ``warning`` or ``error``.
            rule: Rule id (``RD005``) or name (``hardcoded-secret``) to match.
            file: Only findings whose path starts with this prefix.
            limit: Maximum findings to return (capped at 500).
            respect_gitignore: Skip files excluded by ``.gitignore``.
            refresh: Rescan instead of using the cached result.
        """
        try:
            threshold = Severity(min_severity.lower())
        except ValueError as exc:
            raise ValueError("min_severity must be 'info', 'warning' or 'error'") from exc
        limit = max(0, min(limit, MAX_FINDINGS_PER_CALL))
        prefix = file.replace("\\", "/").removeprefix("./") if file else None

        result = self._result(path, respect_gitignore, refresh)
        matched = [
            f
            for f in result.findings
            if f.severity.rank >= threshold.rank
            and (rule is None or rule.lower() in (f.rule_id.lower(), f.rule_name.lower()))
            and (prefix is None or f.path.startswith(prefix))
        ]
        return {
            "root": str(result.root),
            "total": len(matched),
            "returned": min(len(matched), limit),
            "findings": [finding_to_dict(f) for f in matched[:limit]],
        }
