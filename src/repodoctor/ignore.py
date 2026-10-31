"""Dependency-free ``.gitignore`` matching.

Implements the parts of the gitignore format that matter in practice
(see ``git help gitignore``):

* blank lines and ``#`` comments are skipped; ``\\#`` and ``\\!`` escape them;
* trailing spaces are ignored unless escaped with a backslash;
* ``!pattern`` re-includes a previously ignored path;
* a trailing ``/`` matches directories only;
* a pattern containing ``/`` (other than a trailing one) is anchored to the
  directory of its ``.gitignore``; otherwise it matches at any depth;
* ``*``, ``?`` and ``[...]`` never match ``/``;
* ``**`` as a whole path segment matches any number of directories.

As in git, the last matching rule wins, and rules from deeper ``.gitignore``
files are added later so they override shallower ones. A file inside an ignored
directory cannot be re-included, because the walker never descends into it.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

#: Ignore files larger than this are skipped; real ones are a few KB.
MAX_IGNORE_FILE_BYTES = 1_000_000


@dataclass(frozen=True, slots=True)
class IgnoreRule:
    """One compiled line of an ignore file.

    Attributes:
        pattern: The original pattern text, for debugging and reports.
        regex: Compiled matcher applied to paths relative to ``base``.
        negated: ``True`` for ``!pattern`` lines.
        dir_only: ``True`` when the pattern ended with ``/``.
        base: Directory of the ignore file relative to the scan root,
            using ``/`` separators; ``""`` for the root.
    """

    pattern: str
    regex: re.Pattern[str]
    negated: bool
    dir_only: bool
    base: str

    def matches(self, rel_path: str, is_dir: bool) -> bool:
        """Return whether this rule applies to ``rel_path``.

        Args:
            rel_path: Path relative to the scan root, ``/``-separated.
            is_dir: Whether the path is a directory.
        """
        if self.dir_only and not is_dir:
            return False
        if self.base:
            prefix = self.base + "/"
            if not rel_path.startswith(prefix):
                return False
            rel_path = rel_path[len(prefix) :]
        return self.regex.fullmatch(rel_path) is not None


def parse_line(line: str, base: str = "") -> IgnoreRule | None:
    """Compile one ignore-file line, or return ``None`` if it has no effect.

    Args:
        line: Raw line from an ignore file.
        base: Directory of the ignore file relative to the scan root.
    """
    text = line.rstrip("\r\n")
    stripped = text.rstrip(" ")
    if stripped.endswith("\\") and len(stripped) < len(text):
        stripped += " "  # "foo\ " keeps one escaped trailing space
    text = stripped

    if not text or text.startswith("#"):
        return None

    negated = text.startswith("!")
    if negated or text.startswith(("\\!", "\\#")):
        text = text[1:]  # drop the "!" marker or the escaping backslash

    dir_only = text.endswith("/")
    text = text.rstrip("/")
    anchored = "/" in text
    text = text.lstrip("/")
    if not text:
        return None

    return IgnoreRule(
        pattern=line.strip(),
        regex=_translate(text, anchored),
        negated=negated,
        dir_only=dir_only,
        base=base,
    )


def _translate(pattern: str, anchored: bool) -> re.Pattern[str]:
    """Convert a gitignore glob into a compiled regular expression."""
    out: list[str] = [] if anchored else ["(?:.*/)?"]
    i, n = 0, len(pattern)

    while i < n:
        c = pattern[i]
        if c == "*":
            if pattern.startswith("**", i):
                after = i + 2
                seg_start = i == 0 or pattern[i - 1] == "/"
                seg_end = after == n or pattern[after] == "/"
                if seg_start and seg_end:
                    if after == n:
                        out.append(".*")  # trailing "**": everything inside
                    else:
                        out.append("(?:.*/)?")  # "**/": zero or more directories
                        after += 1
                    i = after
                    continue
            out.append("[^/]*")
            i += 1
        elif c == "?":
            out.append("[^/]")
            i += 1
        elif c == "[":
            end = _class_end(pattern, i)
            if end is None:
                out.append(re.escape(c))
                i += 1
            else:
                out.append(_translate_class(pattern[i + 1 : end]))
                i = end + 1
        elif c == "\\" and i + 1 < n:
            out.append(re.escape(pattern[i + 1]))
            i += 2
        else:
            out.append(re.escape(c))
            i += 1

    return re.compile("".join(out))


def _class_end(pattern: str, start: int) -> int | None:
    """Return the index of the ``]`` closing the class opened at ``start``."""
    j = start + 1
    if j < len(pattern) and pattern[j] in "!^":
        j += 1
    if j < len(pattern) and pattern[j] == "]":
        j += 1  # a leading "]" is a literal member
    end = pattern.find("]", j)
    return None if end == -1 else end


def _translate_class(body: str) -> str:
    """Translate the inside of ``[...]`` into a safe regex character class."""
    negate = body[:1] in ("!", "^")
    if negate:
        body = body[1:]
    members = "".join(ch if ch == "-" else re.escape(ch) for ch in body)
    return f"[{'^' if negate else ''}{members}]"


class IgnoreMatcher:
    """An ordered collection of ignore rules; the last matching rule wins."""

    def __init__(self) -> None:
        self._rules: list[IgnoreRule] = []
        self.sources: list[str] = []

    def __len__(self) -> int:
        return len(self._rules)

    def add_lines(self, lines: Iterable[str], base: str = "") -> None:
        """Add rules parsed from ``lines``, relative to directory ``base``."""
        for line in lines:
            rule = parse_line(line, base)
            if rule is not None:
                self._rules.append(rule)

    def add_file(self, path: Path, base: str = "", label: str | None = None) -> bool:
        """Read an ignore file and add its rules.

        The file is only read, never executed or modified. Oversized or
        unreadable files are skipped.

        Args:
            path: The ignore file on disk.
            base: Its directory relative to the scan root.
            label: Name recorded in :attr:`sources`; defaults to the file name.

        Returns:
            ``True`` if the file was loaded.
        """
        try:
            if path.stat().st_size > MAX_IGNORE_FILE_BYTES:
                return False
            text = path.read_bytes().decode("utf-8", errors="replace")
        except OSError:
            return False
        self.add_lines(text.removeprefix("﻿").splitlines(), base)
        self.sources.append(label or path.name)
        return True

    def is_ignored(self, rel_path: str, is_dir: bool) -> bool:
        """Return whether ``rel_path`` is ignored.

        Args:
            rel_path: Path relative to the scan root, ``/``-separated.
            is_dir: Whether the path is a directory.
        """
        ignored = False
        for rule in self._rules:
            if rule.matches(rel_path, is_dir):
                ignored = not rule.negated
        return ignored
