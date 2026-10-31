"""Safe, read-only traversal of a repository.

Safety guarantees (part of the public contract, covered by tests):

* Source files are only ``stat``-ed, never opened, imported or executed.
  The only files read are ignore files (``.gitignore``, ``.git/info/exclude``).
* Symbolic links are not followed, so a scan cannot escape the root or loop.
* Nothing is ever written to the scanned directory.
"""

from __future__ import annotations

import os
import stat
import time
from pathlib import Path

from repodoctor.ignore import IgnoreMatcher
from repodoctor.languages import detect_language
from repodoctor.models import FileInfo, ScanResult

#: Directories that are never useful to scan. ``.git`` is always pruned;
#: the rest are pruned even when no ``.gitignore`` lists them.
DEFAULT_EXCLUDED_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "node_modules",
        "vendor",
        "__pycache__",
        ".venv",
        "venv",
        ".tox",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        "dist",
        "build",
    }
)

GITIGNORE = ".gitignore"


class ScanError(Exception):
    """Raised when a scan cannot start, e.g. the root does not exist."""


def scan(
    root: str | Path,
    *,
    use_gitignore: bool = True,
    excluded_dirs: frozenset[str] = DEFAULT_EXCLUDED_DIRS,
) -> ScanResult:
    """Scan ``root`` and return an inventory of its files.

    Args:
        root: Directory to scan.
        use_gitignore: Apply ``.gitignore`` files and ``.git/info/exclude``.
        excluded_dirs: Directory names to prune at any depth.

    Returns:
        A :class:`ScanResult` describing every included file.

    Raises:
        ScanError: If ``root`` does not exist or is not a directory.
    """
    started = time.perf_counter()
    root_path = Path(root).resolve()
    if not root_path.exists():
        raise ScanError(f"Path does not exist: {root_path}")
    if not root_path.is_dir():
        raise ScanError(f"Not a directory: {root_path}")

    result = ScanResult(root=root_path, gitignore_enabled=use_gitignore)
    matcher = IgnoreMatcher()
    if use_gitignore:
        matcher.add_file(root_path / ".git" / "info" / "exclude", label=".git/info/exclude")

    for dirpath, dirnames, filenames in os.walk(root_path, followlinks=False):
        rel_dir = Path(dirpath).relative_to(root_path).as_posix()
        rel_dir = "" if rel_dir == "." else rel_dir

        # Load this directory's rules before judging its children (git semantics).
        if use_gitignore and GITIGNORE in filenames:
            matcher.add_file(Path(dirpath, GITIGNORE), rel_dir, label=_join(rel_dir, GITIGNORE))

        kept: list[str] = []
        for name in dirnames:
            if name in excluded_dirs:
                result.skipped_dirs += 1
            elif matcher.is_ignored(_join(rel_dir, name), is_dir=True):
                result.ignored_dirs += 1
            else:
                kept.append(name)
        dirnames[:] = sorted(kept)  # in-place: os.walk will not descend into the rest

        for name in sorted(filenames):
            rel = _join(rel_dir, name)
            try:
                st = Path(dirpath, name).lstat()  # the link itself, never its target
            except OSError:
                continue
            if not stat.S_ISREG(st.st_mode):
                continue  # symlinks, sockets, devices, FIFOs
            if matcher.is_ignored(rel, is_dir=False):
                result.ignored_files += 1
                continue
            result.files.append(
                FileInfo(path=rel, size_bytes=st.st_size, language=detect_language(name))
            )

    result.ignore_sources = list(matcher.sources)
    result.duration_seconds = time.perf_counter() - started
    return result


def _join(rel_dir: str, name: str) -> str:
    """Join a root-relative directory and a name with ``/``."""
    return f"{rel_dir}/{name}" if rel_dir else name
