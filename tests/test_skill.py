"""Keep the agent skill (skills/repodoctor/SKILL.md) valid and in sync with the code.

The skill is what AI agents read to decide when and how to run RepoDoctor, so a
stale rule list or a renamed CLI option there would silently mislead them.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import typer

from repodoctor import __version__
from repodoctor.checks import DEFAULT_CHECKS
from repodoctor.cli import app
from repodoctor.scanner import analyze

SKILL_DIR = Path(__file__).resolve().parents[1] / "skills" / "repodoctor"
SKILL_FILE = SKILL_DIR / "SKILL.md"

#: Claude Code and most skill registries cap the description at this length.
MAX_DESCRIPTION_CHARS = 1024


def frontmatter_and_body() -> tuple[dict[str, str], str]:
    """Split SKILL.md into top-level scalar frontmatter fields and the body."""
    text = SKILL_FILE.read_text(encoding="utf-8")
    assert text.startswith("---\n"), "SKILL.md must begin with YAML frontmatter"
    header, separator, body = text[4:].partition("\n---\n")
    assert separator, "frontmatter is not closed with ---"
    fields = dict(re.findall(r"^([a-z_]+):[ \t]*(.*)$", header, flags=re.MULTILINE))
    return fields, body


def test_required_fields() -> None:
    fields, body = frontmatter_and_body()
    assert fields["name"] == SKILL_DIR.name == "repodoctor"
    description = fields["description"]
    assert 50 < len(description) <= MAX_DESCRIPTION_CHARS
    assert "<" not in description and ">" not in description
    assert body.lstrip().startswith("# RepoDoctor")


def test_optional_listing_fields() -> None:
    fields, _ = frontmatter_and_body()
    for key in ("summary", "version", "tags", "keywords", "use_cases"):
        assert key in fields, f"missing frontmatter field: {key}"
    assert fields["version"] == __version__


def test_every_rule_is_documented() -> None:
    _, body = frontmatter_and_body()
    for check in DEFAULT_CHECKS:
        assert check.rule_id in body, f"{check.rule_id} missing from SKILL.md"
        assert check.rule_name in body, f"{check.rule_name} missing from SKILL.md"


def scan_options() -> set[str]:
    """Every option name the ``scan`` command accepts, read from the command itself.

    Introspecting the Click command (rather than parsing ``--help``) keeps the
    test independent of terminal width and colour, which differ in CI.
    """
    command = typer.main.get_command(app)
    params = command.commands["scan"].params  # type: ignore[attr-defined]
    return {name for param in params for name in (*param.opts, *param.secondary_opts)}


def test_documented_options_exist() -> None:
    _, body = frontmatter_and_body()
    known = scan_options()
    assert "--fail-on" in known  # sanity check that introspection works
    options = set(re.findall(r"`(--[a-z-]+)", body))
    assert options, "expected the skill to document some options"
    for option in options:
        assert option in known, f"SKILL.md mentions unknown option {option}"


def test_mcp_tool_names_match_server() -> None:
    pytest.importorskip("mcp.server.mcpserver")
    import asyncio

    from repodoctor.mcp_server import build_server

    _, body = frontmatter_and_body()
    tools = asyncio.run(build_server([SKILL_DIR]).list_tools())
    for tool in tools:
        assert f"`{tool.name}`" in body


def test_skill_passes_its_own_scan() -> None:
    result = analyze(SKILL_DIR)
    assert result.total_files >= 1
    assert result.findings == []
