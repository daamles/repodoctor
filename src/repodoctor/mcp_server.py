"""MCP server exposing RepoDoctor to AI assistants such as Claude.

All tools are read-only: they never execute project code, never write files
and only see directories inside the allowed roots given at start-up. Each tool
is annotated with ``readOnlyHint=True`` so clients can treat it as safe.

The MCP SDK is an optional dependency (``pip install "repodoctor[mcp]"``);
importing this module without it is fine, only :func:`build_server` needs it.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, TypeVar

from repodoctor import __version__
from repodoctor.service import RepoDoctorService
from repodoctor.walker import ScanError

if TYPE_CHECKING:
    from mcp.server.mcpserver import MCPServer

INSTRUCTIONS = """\
RepoDoctor analyses source repositories without executing or modifying them.
Start with scan_repository to get an overview, then use list_findings to drill
into specific severities, rules or files, and get_report for a full write-up.
Secret values are always masked. Paths must be inside the allowed roots;
relative paths are resolved against the first allowed root.
"""


class MissingMCPDependencyError(RuntimeError):
    """Raised when the optional ``mcp`` package is not installed."""


T = TypeVar("T")


def build_server(allowed_roots: Sequence[Path | str]) -> MCPServer:
    """Create the MCP server with RepoDoctor's three read-only tools.

    Args:
        allowed_roots: Directories the tools may scan.

    Raises:
        MissingMCPDependencyError: If the ``mcp`` package is not installed.
    """
    try:
        from mcp.server.mcpserver import MCPServer
        from mcp.server.mcpserver.exceptions import ToolError
        from mcp.types import ToolAnnotations
    except ImportError as exc:  # pragma: no cover - depends on the environment
        raise MissingMCPDependencyError(
            'The MCP server needs the optional dependency: pip install "repodoctor[mcp]"'
        ) from exc

    service = RepoDoctorService(allowed_roots)
    server = MCPServer(name="RepoDoctor", instructions=INSTRUCTIONS, version=__version__)
    read_only = ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    )

    def guarded(call: Callable[[], T]) -> T:
        """Turn expected errors into ToolError so the client sees a clear message."""
        try:
            return call()
        except (ValueError, ScanError) as exc:  # includes AccessDeniedError
            raise ToolError(str(exc)) from exc

    @server.tool(annotations=read_only)
    def scan_repository(path: str = ".", respect_gitignore: bool = True) -> dict[str, Any]:
        """Scan a repository and return a summary plus the most severe findings.

        Reports large files, TODO/FIXME notes, long lines and files, and
        hard-coded secrets (masked). Always performs a fresh scan.

        Args:
            path: Directory to scan. Relative paths use the first allowed root.
            respect_gitignore: Skip files excluded by .gitignore.
        """
        return guarded(lambda: service.scan_repository(path, respect_gitignore))

    @server.tool(annotations=read_only)
    def get_report(
        path: str = ".",
        format: Literal["markdown", "json"] = "markdown",
        respect_gitignore: bool = True,
        refresh: bool = False,
    ) -> str:
        """Return the full RepoDoctor report as Markdown or JSON text.

        Reuses the last scan of this path unless refresh is true.

        Args:
            path: Directory to report on.
            format: "markdown" for people, "json" for further processing.
            respect_gitignore: Skip files excluded by .gitignore.
            refresh: Rescan before reporting.
        """
        return guarded(lambda: service.get_report(path, format, respect_gitignore, refresh))

    @server.tool(annotations=read_only)
    def list_findings(
        path: str = ".",
        min_severity: Literal["info", "warning", "error"] = "info",
        rule: str | None = None,
        file: str | None = None,
        limit: int = 100,
        respect_gitignore: bool = True,
        refresh: bool = False,
    ) -> dict[str, Any]:
        """List findings, optionally filtered by severity, rule and file.

        Args:
            path: Repository to inspect.
            min_severity: Lowest severity to include.
            rule: Rule id such as "RD005" or name such as "hardcoded-secret".
            file: Only findings whose path starts with this prefix, e.g. "src/".
            limit: Maximum number of findings to return (at most 500).
            respect_gitignore: Skip files excluded by .gitignore.
            refresh: Rescan instead of reusing the last scan.
        """
        return guarded(
            lambda: service.list_findings(
                path, min_severity, rule, file, limit, respect_gitignore, refresh
            )
        )

    return server


def run(allowed_roots: Sequence[Path | str]) -> None:
    """Run the server over stdio until the client disconnects."""
    build_server(allowed_roots).run("stdio")
