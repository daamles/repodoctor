"""End-to-end tests of the MCP server through the SDK's own call path."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("mcp.server.mcpserver")

from repodoctor.mcp_server import build_server
from tests import fakes as f


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    (tmp_path / "app.py").write_bytes(f"# {f.FIXME}: now\nK = '{f.AWS_KEY}'\n".encode())
    return tmp_path


def call(server: Any, name: str, arguments: dict[str, Any]) -> Any:
    return asyncio.run(server.call_tool(name, arguments))


def payload(result: Any) -> Any:
    """Return the tool's structured content, or its first text block."""
    if getattr(result, "structured_content", None) is not None:
        return result.structured_content
    return result.content[0].text


def test_exposes_three_read_only_tools(repo: Path) -> None:
    tools = asyncio.run(build_server([repo]).list_tools())

    assert sorted(t.name for t in tools) == ["get_report", "list_findings", "scan_repository"]
    for tool in tools:
        assert tool.annotations is not None
        assert tool.annotations.read_only_hint is True
        assert tool.annotations.destructive_hint is False
        assert tool.description


def test_list_findings_schema_has_enum(repo: Path) -> None:
    tools = {t.name: t for t in asyncio.run(build_server([repo]).list_tools())}
    props = tools["list_findings"].input_schema["properties"]
    assert set(props["min_severity"]["enum"]) == {"info", "warning", "error"}


def test_scan_repository_tool(repo: Path) -> None:
    result = call(build_server([repo]), "scan_repository", {"path": "."})
    data = payload(result)
    data = json.loads(data) if isinstance(data, str) else data

    assert not result.is_error
    assert data["summary"]["findings"]["error"] == 1
    assert f.AWS_KEY not in json.dumps(data)


def test_list_findings_tool(repo: Path) -> None:
    server = build_server([repo])
    data = payload(call(server, "list_findings", {"min_severity": "error"}))
    data = json.loads(data) if isinstance(data, str) else data
    assert data["total"] == 1
    assert data["findings"][0]["rule_id"] == "RD005"


def test_get_report_tool(repo: Path) -> None:
    data = payload(call(build_server([repo]), "get_report", {"format": "markdown"}))
    text = data["result"] if isinstance(data, dict) else data
    assert "# RepoDoctor Report" in text
    assert f.AWS_KEY not in text


def test_expected_errors_reach_the_client_as_tool_errors(
    repo: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    from mcp.server.mcpserver.exceptions import ToolError, UnexpectedToolError

    server = build_server([repo])
    outside = tmp_path_factory.mktemp("outside")
    cases = [
        ("scan_repository", {"path": str(outside)}, "outside the allowed roots"),
        ("scan_repository", {"path": "missing-dir"}, "does not exist"),
        ("list_findings", {"limit": 5, "rule": "RD001", "path": ".."}, "outside the allowed roots"),
    ]
    for name, arguments, message in cases:
        with pytest.raises(ToolError, match=message) as info:
            call(server, name, arguments)
        assert not isinstance(info.value, UnexpectedToolError)
