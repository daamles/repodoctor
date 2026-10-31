from __future__ import annotations

from pathlib import Path

from repodoctor.reader import is_binary, read_text


def test_reads_utf8_text(tmp_path: Path) -> None:
    f = tmp_path / "a.py"
    f.write_bytes("x = 'héllo'\n".encode())
    assert read_text(f) == "x = 'héllo'\n"


def test_strips_bom(tmp_path: Path) -> None:
    f = tmp_path / "a.py"
    f.write_bytes(b"\xef\xbb\xbfprint(1)\n")
    assert read_text(f) == "print(1)\n"


def test_invalid_utf8_is_replaced_not_raised(tmp_path: Path) -> None:
    f = tmp_path / "latin1.php"
    f.write_bytes(b"caf\xe9\n")
    text = read_text(f)
    assert text is not None
    assert text.startswith("caf")


def test_binary_files_are_rejected(tmp_path: Path) -> None:
    f = tmp_path / "image.png"
    f.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
    assert read_text(f) is None


def test_files_over_limit_are_not_read(tmp_path: Path) -> None:
    f = tmp_path / "big.txt"
    f.write_bytes(b"a" * 101)
    assert read_text(f, max_bytes=100) is None
    assert read_text(f, max_bytes=101) == "a" * 101


def test_missing_file_returns_none(tmp_path: Path) -> None:
    assert read_text(tmp_path / "gone.py") is None


def test_is_binary() -> None:
    assert is_binary(b"abc\x00def")
    assert not is_binary(b"plain text\n")
    assert not is_binary(b"")
