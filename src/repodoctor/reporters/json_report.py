"""Machine-readable JSON report.

The structure is versioned with ``schema_version`` so tools consuming it can
detect breaking changes. Secret values never appear: findings only carry the
already-masked messages produced by the checks.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from repodoctor import __author__, __version__
from repodoctor.checks import DEFAULT_CHECKS
from repodoctor.models import Finding, ScanResult

SCHEMA_VERSION = 1


def finding_to_dict(finding: Finding) -> dict[str, Any]:
    """Serialise one finding."""
    return {
        "rule_id": finding.rule_id,
        "rule_name": finding.rule_name,
        "severity": finding.severity.value,
        "path": finding.path,
        "line": finding.line,
        "message": finding.message,
    }


def summary_to_dict(result: ScanResult) -> dict[str, Any]:
    """Everything about a scan except the individual findings."""
    sizes = result.language_bytes()
    return {
        "files": result.total_files,
        "bytes": result.total_bytes,
        "languages": {
            language.value: {"files": count, "bytes": sizes.get(language, 0)}
            for language, count in result.language_counts().items()
        },
        "findings": {s.value: n for s, n in result.severity_counts().items()},
        "suppressed_findings": result.suppressed_findings,
        "ignored_files": result.ignored_files,
        "ignored_dirs": result.ignored_dirs,
        "skipped_dirs": result.skipped_dirs,
        "unreadable_files": result.unreadable_files,
        "duration_seconds": round(result.duration_seconds, 3),
    }


def build_report(result: ScanResult, generated_at: datetime | None = None) -> dict[str, Any]:
    """Build the full report as plain Python data.

    Args:
        result: The analysed scan.
        generated_at: Timestamp to record; defaults to now (UTC).
    """
    timestamp = (generated_at or datetime.now(UTC)).replace(microsecond=0)
    return {
        "schema_version": SCHEMA_VERSION,
        "generator": {"name": "RepoDoctor", "version": __version__, "author": __author__},
        "generated_at": timestamp.isoformat().replace("+00:00", "Z"),
        "root": str(result.root),
        "gitignore_enabled": result.gitignore_enabled,
        "ignore_sources": list(result.ignore_sources),
        "summary": summary_to_dict(result),
        "rules": [
            {"rule_id": c.rule_id, "rule_name": c.rule_name, "description": c.description}
            for c in DEFAULT_CHECKS
        ],
        "findings": [finding_to_dict(f) for f in result.findings],
    }


def render_json(result: ScanResult, generated_at: datetime | None = None) -> str:
    """Render the report as pretty-printed JSON text ending with a newline."""
    return json.dumps(build_report(result, generated_at), indent=2, ensure_ascii=False) + "\n"
