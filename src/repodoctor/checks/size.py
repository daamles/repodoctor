"""Size-related checks: oversized files and overly long source files."""

from __future__ import annotations

from collections.abc import Iterator

from repodoctor.checks.base import Check, FileContext
from repodoctor.models import Finding, Severity


def _mb(num: int) -> str:
    return f"{num / (1024 * 1024):.1f} MB"


class LargeFileCheck(Check):
    """Flag files above a size limit (uses ``stat`` only, never reads)."""

    rule_id = "RD001"
    rule_name = "large-file"
    description = "File is larger than the configured limit; consider Git LFS or removing it."

    def check(self, ctx: FileContext) -> Iterator[Finding]:
        size = ctx.info.size_bytes
        limit = ctx.config.large_file_bytes
        if size > limit:
            yield self.finding(
                ctx,
                Severity.WARNING,
                f"File is {_mb(size)} (limit {_mb(limit)}); consider Git LFS or removing it.",
            )


class LongFileCheck(Check):
    """Flag source files with too many lines; they are hard to review."""

    rule_id = "RD004"
    rule_name = "long-file"
    description = "Source file has more lines than the configured limit."

    def check(self, ctx: FileContext) -> Iterator[Finding]:
        if not ctx.is_source or ctx.is_minified or ctx.lines is None:
            return
        count = len(ctx.lines)
        limit = ctx.config.max_file_lines
        if count > limit:
            yield self.finding(
                ctx,
                Severity.WARNING,
                f"File has {count} lines (limit {limit}); consider splitting it.",
            )
