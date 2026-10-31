"""The MCP-independent service: path confinement, caching and filters."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from repodoctor.service import AccessDeniedError, RepoDoctorService
from tests import fakes as f


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "workspace" / "project"
    (root / "src").mkdir(parents=True)
    (root / "src" / "app.py").write_bytes(f"# {f.TODO}: later\nK = '{f.AWS_KEY}'\n".encode())
    (root / "lib.js").write_bytes(f"// {f.FIXME}: now\n".encode())
    return root


def test_requires_a_root() -> None:
    with pytest.raises(ValueError):
        RepoDoctorService([])


def test_relative_paths_use_first_root(repo: Path) -> None:
    service = RepoDoctorService([repo])
    assert service.resolve(".") == repo.resolve()
    assert service.resolve("src") == (repo / "src").resolve()


@pytest.mark.parametrize("escape", ["..", "../..", "src/../../.."])
def test_paths_outside_roots_are_denied(repo: Path, escape: str) -> None:
    with pytest.raises(AccessDeniedError):
        RepoDoctorService([repo]).resolve(escape)


def test_absolute_path_outside_roots_is_denied(repo: Path, tmp_path: Path) -> None:
    other = tmp_path / "secret-place"
    other.mkdir()
    with pytest.raises(AccessDeniedError):
        RepoDoctorService([repo]).scan_repository(str(other))


def test_sibling_with_common_prefix_is_denied(tmp_path: Path) -> None:
    allowed = tmp_path / "app"
    sibling = tmp_path / "app-secrets"
    allowed.mkdir()
    sibling.mkdir()
    with pytest.raises(AccessDeniedError):
        RepoDoctorService([allowed]).resolve(str(sibling))


def test_scan_repository_summary(repo: Path) -> None:
    data = RepoDoctorService([repo]).scan_repository()

    assert data["summary"]["files"] == 2
    assert data["summary"]["findings"] == {"error": 1, "warning": 1, "info": 1}
    assert data["total_findings"] == 3
    assert data["findings_preview"][0]["rule_id"] == "RD005"
    assert f.AWS_KEY not in json.dumps(data)


def test_list_findings_filters(repo: Path) -> None:
    service = RepoDoctorService([repo])

    assert service.list_findings(min_severity="warning")["total"] == 2
    assert service.list_findings(min_severity="ERROR")["total"] == 1
    assert service.list_findings(rule="RD002")["total"] == 2
    assert service.list_findings(rule="hardcoded-secret")["total"] == 1
    assert service.list_findings(file="src/")["total"] == 2
    assert service.list_findings(file="./lib.js")["total"] == 1

    limited = service.list_findings(limit=1)
    assert limited["total"] == 3
    assert limited["returned"] == 1
    assert len(limited["findings"]) == 1


def test_invalid_arguments(repo: Path) -> None:
    service = RepoDoctorService([repo])
    with pytest.raises(ValueError, match="min_severity"):
        service.list_findings(min_severity="critical")
    with pytest.raises(ValueError, match="format"):
        service.get_report(format="pdf")


def test_get_report_formats(repo: Path) -> None:
    service = RepoDoctorService([repo])
    assert service.get_report(format="markdown").startswith("<!-- repodoctor: ignore-file")
    assert json.loads(service.get_report(format="json"))["summary"]["files"] == 2


def test_cache_and_refresh(repo: Path) -> None:
    service = RepoDoctorService([repo])
    service.scan_repository()
    (repo / "new.py").write_bytes(f"# {f.FIXME}: added later\n".encode())

    assert service.list_findings()["total"] == 3  # cached
    assert service.list_findings(refresh=True)["total"] == 4
    assert service.scan_repository()["total_findings"] == 4  # always fresh


def test_service_never_writes(repo: Path) -> None:
    before = {p: p.stat().st_mtime_ns for p in repo.rglob("*")}
    service = RepoDoctorService([repo])
    service.scan_repository()
    service.get_report(format="json")
    service.list_findings()
    assert {p: p.stat().st_mtime_ns for p in repo.rglob("*")} == before
