"""Detect credentials that were committed to source code by mistake.

Two layers keep noise low:

1. **Known formats** (AWS, GitHub, Stripe, Slack, Google, OpenAI, Anthropic,
   private keys, database URLs, JWTs) are matched by precise patterns.
2. **Generic assignments** such as ``password = "..."`` are only reported when
   the value looks random (Shannon entropy) and is not an obvious placeholder.

Secret values are never stored, printed or reported in clear text: every
finding carries a masked value produced by :func:`mask_secret`, and
:func:`redact` lets other checks scrub secrets from text they display.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass

from repodoctor.checks.base import Check, FileContext
from repodoctor.models import Finding, Severity


@dataclass(frozen=True, slots=True)
class SecretPattern:
    """A known credential format.

    Attributes:
        kind: Human-readable name used in messages.
        regex: Compiled pattern; ``group`` selects the secret value.
        severity: Severity of a match.
        group: Capture group holding the value, or ``None`` when the whole
            match is a marker with no value worth showing (private keys).
    """

    kind: str
    regex: re.Pattern[str]
    severity: Severity = Severity.ERROR
    group: int | None = 1


@dataclass(frozen=True, slots=True)
class SecretMatch:
    """A secret found on one line; ``start``/``end`` delimit ``value``."""

    kind: str
    severity: Severity
    value: str
    start: int
    end: int


# Order matters: earlier patterns win when matches overlap (Anthropic before OpenAI).
KNOWN_PATTERNS: tuple[SecretPattern, ...] = (
    SecretPattern(
        "private key", re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----"), group=None
    ),
    SecretPattern(
        "AWS access key ID", re.compile(r"(?<![A-Z0-9])((?:AKIA|ASIA)[0-9A-Z]{16})(?![A-Z0-9])")
    ),
    SecretPattern("GitHub token", re.compile(r"\b((?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36,255})\b")),
    SecretPattern("GitHub fine-grained token", re.compile(r"\b(github_pat_[A-Za-z0-9_]{60,255})")),
    SecretPattern("Anthropic API key", re.compile(r"\b(sk-ant-[A-Za-z0-9_-]{20,})")),
    SecretPattern("OpenAI API key", re.compile(r"\b(sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{32,})")),
    SecretPattern("Stripe live key", re.compile(r"\b((?:sk|rk)_live_[A-Za-z0-9]{20,})")),
    SecretPattern("Slack token", re.compile(r"\b(xox[abposr]-[A-Za-z0-9-]{10,})")),
    SecretPattern("Google API key", re.compile(r"\b(AIza[0-9A-Za-z_-]{35})")),
    SecretPattern(
        "database URL password",
        re.compile(
            r"\b(?:postgres(?:ql)?|mysql|mariadb|mssql|mongodb(?:\+srv)?|rediss?|amqps?)"
            r"://[^\s:/@'\"]+:([^\s@/'\"]+)@"
        ),
    ),
    SecretPattern(
        "JSON Web Token",
        re.compile(r"\b(eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,})"),
        severity=Severity.WARNING,
    ),
)

_KEYWORDS = (
    r"password|passwd|pwd|secret|api[_-]?key|access[_-]?key|auth[_-]?token|"
    r"access[_-]?token|refresh[_-]?token|client[_-]?secret|private[_-]?key|token|credentials?"
)

# password = "value", "api_key": "value", 'secret' => 'value', TOKEN := "value"
_GENERIC_QUOTED = re.compile(
    rf"(?i)(?P<key>[\w.-]*(?:{_KEYWORDS})[\w.-]*)['\"]?\s*(?:=|:=|:|=>)\s*"
    r"(?P<q>['\"])(?P<value>[^'\"\r\n]{8,})(?P=q)"
)

# DB_PASSWORD=value in .env / .ini style files (unquoted values allowed).
_GENERIC_ENV = re.compile(
    rf"(?i)^\s*(?:export\s+)?(?P<key>[\w.-]*(?:{_KEYWORDS})[\w.-]*)\s*[=:]\s*"
    r"['\"]?(?P<value>[^\s'\"#]{8,})['\"]?\s*(?:#.*)?$"
)

#: Keys that merely *describe* a secret rather than hold one.
_NON_SECRET_KEY_SUFFIXES = (
    "url", "uri", "path", "file", "name", "type", "header", "field", "length", "id",
    "endpoint", "env", "var", "prompt", "label", "placeholder", "pattern", "regex",
)  # fmt: skip

#: Substrings that mark a value as an example rather than a real credential.
_PLACEHOLDER_MARKERS = (
    "example", "sample", "dummy", "placeholder", "changeme", "change_me", "change-me",
    "your_", "your-", "yourpassword", "xxxx", "<", ">", "${", "{{", "%(", "%s",
    "redacted", "fake", "test", "todo", "replace", "insert",
)  # fmt: skip

#: ``{name}``, ``{obj.attr}``, ``{0}``: interpolation, not a literal value.
_INTERPOLATION_RE = re.compile(r"\{[\w.\[\]'\"()-]*\}")

ENV_FILE_SUFFIXES = (".env", ".ini", ".cfg", ".conf", ".properties")

#: Minimum Shannon entropy (bits per character) for generic values.
GENERIC_MIN_ENTROPY = 3.0

MASK = "*" * 8


def shannon_entropy(value: str) -> float:
    """Bits of entropy per character; random tokens score ~4-6, words ~2-3."""
    if not value:
        return 0.0
    length = len(value)
    return -sum(n / length * math.log2(n / length) for n in Counter(value).values())


def is_placeholder(value: str) -> bool:
    """Return whether ``value`` is an obvious example or an already-masked value."""
    lower = value.lower()
    if any(marker in lower for marker in _PLACEHOLDER_MARKERS):
        return True
    return set(value) <= set("*xX.-_#0")  # "********", "xxxx-xxxx", "0000"


def mask_secret(value: str) -> str:
    """Hide a secret, keeping just enough to recognise it.

    The mask has a fixed width so it does not reveal the secret's length.

    >>> mask_secret("abcd1234efgh5678ijkl9012")
    'abcd********9012'
    """
    keep = 4 if len(value) >= 24 else 2 if len(value) >= 12 else 0
    return f"{value[:keep]}{MASK}{value[-keep:] if keep else ''}"


def is_env_file(path: str) -> bool:
    """Whether ``path`` is a config file where unquoted ``KEY=value`` is normal."""
    name = path.rsplit("/", 1)[-1].lower()
    return name.startswith(".env") or name.endswith(ENV_FILE_SUFFIXES)


def find_secrets(line: str, env_style: bool = False) -> list[SecretMatch]:
    """Return the secrets on one line, without overlapping matches.

    Args:
        line: A single line of text.
        env_style: Also accept unquoted ``KEY=value`` assignments.
    """
    found: list[SecretMatch] = []

    def overlaps(start: int, end: int) -> bool:
        return any(start < m.end and m.start < end for m in found)

    for pattern in KNOWN_PATTERNS:
        for match in pattern.regex.finditer(line):
            group = pattern.group or 0
            value, start, end = match.group(group), match.start(group), match.end(group)
            if pattern.group is not None and is_placeholder(value):
                continue
            if not overlaps(start, end):
                found.append(SecretMatch(pattern.kind, pattern.severity, value, start, end))

    if found:
        return found  # a precise match beats a guess on the same line

    generic = [_GENERIC_QUOTED] + ([_GENERIC_ENV] if env_style else [])
    for regex in generic:
        for match in regex.finditer(line):
            key, value = match.group("key"), match.group("value")
            if not _looks_like_generic_secret(key, value):
                continue
            start, end = match.start("value"), match.end("value")
            if not overlaps(start, end):
                found.append(SecretMatch(f"secret in '{key}'", Severity.WARNING, value, start, end))
    return found


def _looks_like_generic_secret(key: str, value: str) -> bool:
    key_lower = key.lower().rstrip("_-.")
    if key_lower.endswith(_NON_SECRET_KEY_SUFFIXES):
        return False
    if value.startswith(("http://", "https://", "/", "./", "$", "%")):
        return False
    if " " in value.strip():
        return False  # prose, not a credential
    if _INTERPOLATION_RE.search(value):
        return False  # f-string / template / format placeholder such as {config.key}
    return not is_placeholder(value) and shannon_entropy(value) >= GENERIC_MIN_ENTROPY


def redact(text: str, env_style: bool = False) -> str:
    """Return ``text`` with every detected secret replaced by its mask."""
    for match in sorted(find_secrets(text, env_style), key=lambda m: m.start, reverse=True):
        text = text[: match.start] + mask_secret(match.value) + text[match.end :]
    return text


class SecretCheck(Check):
    """Report hard-coded credentials, always masked."""

    rule_id = "RD005"
    rule_name = "hardcoded-secret"
    description = "Possible credential committed to source (value is masked in reports)."

    def check(self, ctx: FileContext) -> Iterator[Finding]:
        if ctx.lines is None:
            return
        env_style = is_env_file(ctx.path)
        for number, line in enumerate(ctx.lines, start=1):
            for match in find_secrets(line, env_style):
                if match.kind == "private key":
                    message = "Private key block committed to the repository."
                else:
                    message = f"Possible {match.kind}: {mask_secret(match.value)}"
                yield self.finding(ctx, match.severity, message, line=number)
