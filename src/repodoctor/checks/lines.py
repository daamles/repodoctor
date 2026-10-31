"""Line-level style check: overly long lines in source files."""

from __future__ import annotations

from collections.abc import Iterator

from repodoctor.checks.base import Check, FileContext
from repodoctor.models import Finding, Severity


class LongLineCheck(Check):
    """Report source files containing lines above the length limit.

    One finding is produced per file (pointing at the first long line) rather
    than one per line, so a single generated file cannot flood the report.
    """

    rule_id = "RD003"
    rule_name = "long-line"
    description = "Source file contains lines longer than the configured limit."

    def check(self, ctx: FileContext) -> Iterator[Finding]:
        if not ctx.is_source or ctx.is_minified or ctx.lines is None:
            return
        limit = ctx.config.max_line_length
        long_lines = [n for n, text in enumerate(ctx.lines, start=1) if len(text) > limit]
        if not long_lines:
            return
        first = long_lines[0]
        count = len(long_lines)
        noun = "line exceeds" if count == 1 else "lines exceed"
        yield self.finding(
            ctx,
            Severity.INFO,
            f"{count} {noun} {limit} characters (first: {len(ctx.lines[first - 1])} chars).",
            line=first,
        )
