"""Integration tests: the walker applying real ignore files on disk."""

from __future__ import annotations

from pathlib import Path

from repodoctor.walker import scan


def make(root: Path, files: dict[str, str]) -> Path:
    for rel, content in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content.encode("utf-8"))
    return root


def paths(root: Path, **kwargs: bool) -> set[str]:
    return {f.path for f in scan(root, **kwargs).files}


def test_root_gitignore_excludes_files_and_dirs(tmp_path: Path) -> None:
    make(
        tmp_path,
        {
            ".gitignore": "*.log\ncache/\n.env\n",
            "app.py": "",
            "debug.log": "",
            "cache/data.bin": "",
            "cache/more/x.py": "",
            ".env": "SECRET=1",
        },
    )
    result = scan(tmp_path)

    assert {f.path for f in result.files} == {".gitignore", "app.py"}
    assert result.ignored_files == 2  # debug.log, .env
    assert result.ignored_dirs == 1  # cache/ (its contents are never visited)
    assert result.ignore_sources == [".gitignore"]


def test_nested_gitignore_and_negation(tmp_path: Path) -> None:
    make(
        tmp_path,
        {
            ".gitignore": "*.log\n",
            "a.log": "",
            "app/.gitignore": "!important.log\n/local.py\n",
            "app/debug.log": "",
            "app/important.log": "",
            "app/local.py": "",
            "app/sub/local.py": "",
        },
    )
    assert paths(tmp_path) == {
        ".gitignore",
        "app/.gitignore",
        "app/important.log",
        "app/sub/local.py",
    }


def test_file_in_ignored_dir_cannot_be_reincluded(tmp_path: Path) -> None:
    # Matches git: "It is not possible to re-include a file if a parent
    # directory of that file is excluded."
    make(tmp_path, {".gitignore": "logs/\n!logs/keep.log\n", "logs/keep.log": ""})
    assert paths(tmp_path) == {".gitignore"}


def test_no_gitignore_flag_includes_everything(tmp_path: Path) -> None:
    make(tmp_path, {".gitignore": "*.log\n", "a.log": "", "b.py": ""})
    result = scan(tmp_path, use_gitignore=False)

    assert {f.path for f in result.files} == {".gitignore", "a.log", "b.py"}
    assert result.ignored_files == 0
    assert result.ignore_sources == []


def test_git_info_exclude_is_respected(tmp_path: Path) -> None:
    make(tmp_path, {".git/info/exclude": "notes.txt\n", "notes.txt": "", "main.py": ""})
    result = scan(tmp_path)

    assert {f.path for f in result.files} == {"main.py"}
    assert ".git/info/exclude" in result.ignore_sources


def test_builtin_exclusions_still_apply_without_gitignore(tmp_path: Path) -> None:
    make(tmp_path, {"node_modules/x.js": "", "main.js": ""})
    assert paths(tmp_path, use_gitignore=False) == {"main.js"}


def test_gitignore_reading_is_read_only(tmp_path: Path) -> None:
    make(tmp_path, {".gitignore": "*.log\n", "a.log": "x", "b.py": "y"})
    before = {p: p.stat().st_mtime_ns for p in tmp_path.rglob("*") if p.is_file()}
    scan(tmp_path)
    after = {p: p.stat().st_mtime_ns for p in tmp_path.rglob("*") if p.is_file()}
    assert before == after


def test_oversized_gitignore_is_skipped(tmp_path: Path) -> None:
    make(tmp_path, {"a.log": "", "b.py": ""})
    (tmp_path / ".gitignore").write_bytes(b"*.log\n" + b"#" * 1_100_000)
    result = scan(tmp_path)

    assert "a.log" in {f.path for f in result.files}
    assert result.ignore_sources == []
