from __future__ import annotations

import pytest

from repodoctor.languages import Language, detect_language


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("main.py", Language.PYTHON),
        ("stubs.pyi", Language.PYTHON),
        ("index.php", Language.PHP),
        ("view.phtml", Language.PHP),
        ("app.js", Language.JAVASCRIPT),
        ("mod.mjs", Language.JAVASCRIPT),
        ("cfg.cjs", Language.JAVASCRIPT),
        ("Comp.JSX", Language.JAVASCRIPT),
        ("README.md", Language.OTHER),
        ("Makefile", Language.OTHER),
        ("archive.tar.gz", Language.OTHER),
    ],
)
def test_detect_language(name: str, expected: Language) -> None:
    assert detect_language(name) is expected


def test_detect_language_uses_last_suffix_with_directories() -> None:
    assert detect_language("src/my.module/app.py") is Language.PYTHON
