"""Unit tests for the gitignore matcher, independent of the filesystem."""

from __future__ import annotations

import pytest

from repodoctor.ignore import IgnoreMatcher, parse_line


def matcher(*lines: str, base: str = "") -> IgnoreMatcher:
    m = IgnoreMatcher()
    m.add_lines(lines, base)
    return m


@pytest.mark.parametrize("line", ["", "   ", "# comment", "/", "!"])
def test_lines_without_effect(line: str) -> None:
    assert parse_line(line) is None


@pytest.mark.parametrize(
    ("pattern", "path", "is_dir", "expected"),
    [
        # Unanchored patterns match at any depth.
        ("*.log", "a.log", False, True),
        ("*.log", "x/y/a.log", False, True),
        ("*.log", "a.log.txt", False, False),
        ("secret", "deep/secret", False, True),
        # A leading slash anchors to the ignore file's directory.
        ("/build", "build", True, True),
        ("/build", "src/build", True, False),
        # A trailing slash matches directories only.
        ("out/", "out", True, True),
        ("out/", "out", False, False),
        ("out/", "a/out", True, True),
        # A slash in the middle also anchors.
        ("doc/*.txt", "doc/a.txt", False, True),
        ("doc/*.txt", "doc/x/a.txt", False, False),
        ("doc/*.txt", "x/doc/a.txt", False, False),
        # Double-star forms.
        ("**/foo", "foo", False, True),
        ("**/foo", "a/b/foo", False, True),
        ("foo/**", "foo/a", False, True),
        ("foo/**", "foo/a/b", False, True),
        ("foo/**", "foo", True, False),
        ("a/**/b", "a/b", False, True),
        ("a/**/b", "a/x/y/b", False, True),
        ("a/**/b", "a/xb", False, False),
        # "**" not forming a whole segment behaves like "*".
        ("a**b", "axxb", False, True),
        ("a**b", "ax/xb", False, False),
        # Single-character wildcards and classes never cross "/".
        ("?.py", "a.py", False, True),
        ("?.py", "ab.py", False, False),
        ("file[0-9].txt", "file7.txt", False, True),
        ("file[0-9].txt", "filex.txt", False, False),
        ("file[!0-9].txt", "filex.txt", False, True),
        ("*", "a/b", False, True),  # matches the basename at depth
        # Escapes.
        ("\\#notes", "#notes", False, True),
        ("\\!bang", "!bang", False, True),
        ("trail\\ ", "trail ", False, True),
        ("trailing   ", "trailing", False, True),
        # Regex metacharacters are literal.
        ("a+b(c).txt", "a+b(c).txt", False, True),
        ("a+b(c).txt", "aab(c).txt", False, False),
        # Unclosed bracket is a literal.
        ("[abc", "[abc", False, True),
    ],
)
def test_pattern_matching(pattern: str, path: str, is_dir: bool, expected: bool) -> None:
    assert matcher(pattern).is_ignored(path, is_dir) is expected


def test_negation_last_match_wins() -> None:
    m = matcher("*.log", "!keep.log")
    assert m.is_ignored("debug.log", False)
    assert not m.is_ignored("keep.log", False)

    m = matcher("!keep.log", "*.log")  # order matters
    assert m.is_ignored("keep.log", False)


def test_rules_are_scoped_to_their_base_directory() -> None:
    m = matcher("*.tmp", "/local", base="sub")
    assert m.is_ignored("sub/x.tmp", False)
    assert m.is_ignored("sub/deeper/x.tmp", False)
    assert not m.is_ignored("x.tmp", False)
    assert m.is_ignored("sub/local", False)
    assert not m.is_ignored("sub/deeper/local", False)
    assert not m.is_ignored("sub", True)  # a dir's own rules never apply to itself


def test_deeper_rules_override_shallower() -> None:
    m = IgnoreMatcher()
    m.add_lines(["*.log"])
    m.add_lines(["!important.log"], base="app")
    assert m.is_ignored("app/debug.log", False)
    assert not m.is_ignored("app/important.log", False)
    assert m.is_ignored("important.log", False)


def test_crlf_and_comments() -> None:
    m = matcher("# header\r\n", "*.bak\r\n", "\r\n")
    assert len(m) == 1
    assert m.is_ignored("x.bak", False)
