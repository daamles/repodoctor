"""Safe reading of file contents for inspection.

This is the only module that opens source files. It guarantees that content is
treated purely as text data: files are opened read-only in binary mode, size is
capped before reading, binary files are rejected, and decoding never fails.
Nothing read here is ever executed, imported or evaluated.
"""

from __future__ import annotations

from pathlib import Path

#: Files larger than this are not read; size-based checks still apply.
DEFAULT_MAX_READ_BYTES = 2 * 1024 * 1024

#: How many leading bytes to inspect when deciding whether a file is binary.
BINARY_SNIFF_BYTES = 8192


def is_binary(sample: bytes) -> bool:
    """Return whether ``sample`` looks like binary data.

    A NUL byte almost never appears in text (UTF-8, Latin-1, source code) but
    is common in images, archives and executables. Git uses the same heuristic.
    """
    return b"\x00" in sample[:BINARY_SNIFF_BYTES]


def read_text(path: Path, max_bytes: int = DEFAULT_MAX_READ_BYTES) -> str | None:
    """Read ``path`` as text, or return ``None`` if it should not be inspected.

    Args:
        path: File to read.
        max_bytes: Files larger than this are skipped.

    Returns:
        The decoded text (invalid UTF-8 is replaced, a BOM is removed), or
        ``None`` if the file is too large, binary or unreadable.
    """
    try:
        if path.stat().st_size > max_bytes:
            return None
        with path.open("rb") as handle:
            data = handle.read(max_bytes + 1)
    except OSError:
        return None
    if len(data) > max_bytes or is_binary(data):
        return None  # grew after stat, or not text
    return data.decode("utf-8", errors="replace").removeprefix("﻿")
