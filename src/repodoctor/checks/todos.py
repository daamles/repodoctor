"""Detect leftover work markers such as ``TODO`` and ``FIXME``.

In source files a marker only counts inside a comment, so string literals and
identifiers that merely contain the word are not reported. In other text files
(Markdown, plain text) a marker counts anywhere on the line.
"""

from __future__ import annotations

import re
from collections.abc import Iterator

from repodoctor.checks.base import Check, FileContext
from repodoctor.checks.secrets import is_env_file, redact
from repodoctor.models import Finding, Severity

#: Markers and how seriously to treat them; fix-me and hack signal broken code.
MARKER_SEVERITY: dict[str, Severity] = {
    "TODO": Severity.INFO,
    "XXX": Severity.INFO,
    "FIXME": Severity.WARNING,
    "HACK": Severity.WARNING,
}

# A marker must start the line, follow whitespace, or directly follow a comment
# opener ("//TODO" counts, "word/TODO" does not). Then: upper-case whole word,
# optional "(owner)", and ":" / whitespace / a comment closer / end of line.
_MARKER_RE = re.compile(
    r"(?:^|(?<=\s)|(?<=#)|(?<=//)|(?<=\*)|(?<=!--))"
    r"(" + "|".join(MARKER_SEVERITY) + r")\b(?:\([^)]*\))?"
    r"(?=:|\s|$|\*/|-->|\?>)[:\-\s]*(.*)"
)

# Comment openers for Python, PHP and JavaScript, plus "*" block continuation lines.
_COMMENT_START_RE = re.compile(r"#|//|/\*|<!--|^\s*\*")

MAX_NOTE_CHARS = 80


def _clean_note(text: str, limit: int = MAX_NOTE_CHARS) -> str:
    """Collapse whitespace, drop comment closers and truncate."""
    text = " ".join(text.split())
    for closer in ("*/", "-->", "?>"):
        text = text.removesuffix(closer).rstrip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


class TodoCheck(Check):
    """Report ``TODO``, ``FIXME``, ``HACK`` and ``XXX`` markers."""

    rule_id = "RD002"
    rule_name = "todo-comment"
    description = "Leftover work marker (TODO, FIXME, HACK, XXX)."

    def check(self, ctx: FileContext) -> Iterator[Finding]:
        if ctx.is_minified or ctx.lines is None:
            return
        require_comment = ctx.is_source
        for number, text in enumerate(ctx.lines, start=1):
            match = _MARKER_RE.search(text)
            if match is None:
                continue
            if require_comment and not _COMMENT_START_RE.search(text[: match.start()]):
                continue
            # Notes are shown in reports, so scrub any secret written in them.
            note = _clean_note(redact(match.group(2), is_env_file(ctx.path)))
            marker = match.group(1)
            message = f"{marker}: {note}" if note else marker
            yield self.finding(ctx, MARKER_SEVERITY[marker], message, line=number)
