"""Shared fixtures: build small throwaway repositories in tmp_path."""

from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture
def sample_repo(tmp_path: Path) -> Path:
    """A tiny mixed-language repository with some noise directories."""
    files = {
        "app.py": "print('hello')\n",
        "pkg/util.py": "def f():\n    return 1\n",
        "web/index.php": "<?php echo 'hi'; ?>\n",
        "web/main.js": "console.log('hi');\n",
        "web/App.JSX": "export default () => null;\n",
        "README.md": "# demo\n",
        "node_modules/lib/index.js": "module.exports = 1;\n",
        ".git/config": "[core]\n",
        "pkg/__pycache__/util.cpython-311.pyc": "",
    }
    for rel, content in files.items():
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        # write_bytes avoids Windows translating "\n" to "\r\n", so file sizes
        # are identical on every OS.
        target.write_bytes(content.encode("utf-8"))
    return tmp_path
