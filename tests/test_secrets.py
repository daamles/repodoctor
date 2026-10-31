"""Tests for secret detection, masking and redaction (RD005)."""

from __future__ import annotations

from pathlib import Path

import pytest

from repodoctor.checks import CheckConfig, FileContext, SecretCheck
from repodoctor.checks.secrets import (
    find_secrets,
    is_env_file,
    is_placeholder,
    mask_secret,
    redact,
    shannon_entropy,
)
from repodoctor.languages import detect_language
from repodoctor.models import FileInfo, Severity
from tests import fakes as f


def kinds(line: str, env_style: bool = False) -> list[str]:
    return [m.kind for m in find_secrets(line, env_style)]


@pytest.mark.parametrize(
    ("line", "kind"),
    [
        (f'aws = "{f.AWS_KEY}"', "AWS access key ID"),
        (f"GITHUB_TOKEN={f.GITHUB_TOKEN}", "GitHub token"),
        (f"token: {f.GITHUB_PAT}", "GitHub fine-grained token"),
        (f"stripe.api_key = '{f.STRIPE_KEY}'", "Stripe live key"),
        (f"slack = '{f.SLACK_TOKEN}'", "Slack token"),
        (f"const key = '{f.GOOGLE_KEY}';", "Google API key"),
        (f"client = Anthropic(api_key='{f.ANTHROPIC_KEY}')", "Anthropic API key"),
        (f"openai.api_key = '{f.OPENAI_KEY}'", "OpenAI API key"),
        (f"Authorization: Bearer {f.JWT}", "JSON Web Token"),
        (f.PRIVATE_KEY_HEADER, "private key"),
        (f'DATABASE_URL = "{f.DB_URL}"', "database URL password"),
    ],
)
def test_known_formats(line: str, kind: str) -> None:
    assert kinds(line) == [kind]


def test_anthropic_key_is_not_also_reported_as_openai() -> None:
    assert kinds(f.ANTHROPIC_KEY) == ["Anthropic API key"]


def test_database_url_reports_only_the_password() -> None:
    [match] = find_secrets(f.DB_URL)
    assert match.value == f.DB_PASSWORD


@pytest.mark.parametrize(
    "line",
    [
        f'{f.PASSWORD_KEY} = "{f.GENERIC_PASSWORD}"',  # Python
        f"'{f.PASSWORD_KEY}' => '{f.GENERIC_PASSWORD}',",  # PHP array
        f'"{f.API_KEY_NAME}": "{f.GENERIC_PASSWORD}"',  # JSON / JS object
        f'$db_{f.PASSWORD_KEY} = "{f.GENERIC_PASSWORD}";',  # PHP variable
    ],
)
def test_generic_assignments(line: str) -> None:
    [match] = find_secrets(line)
    assert match.severity is Severity.WARNING
    assert match.value == f.GENERIC_PASSWORD


@pytest.mark.parametrize(
    "line",
    [
        f'{f.PASSWORD_KEY} = "hunter22"',  # low entropy
        f'{f.PASSWORD_KEY} = "your_password_here"',  # placeholder
        f'{f.PASSWORD_KEY} = "changeme123"',
        f'{f.PASSWORD_KEY} = "********"',  # already masked
        f'{f.PASSWORD_KEY} = os.environ["DB_PASS"]',  # not a literal
        f'{f.PASSWORD_KEY}_url = "https://example.com/reset"',  # describes, not holds
        f'token_endpoint = "/oauth/{f.GENERIC_PASSWORD}"',
        f'{f.PASSWORD_KEY}_label = "Enter your {f.PASSWORD_KEY} please"',
        "aws_key = 'AKIAIOSFODNN7EXAMPLE'",  # AWS documentation example
        f'{f.PASSWORD_KEY} = "{{{{ vault_db_pass }}}}"',  # template
        "api_key = f'{settings.STRIPE_KEY}'",  # Python f-string interpolation
        "const token = `${process.env.TOKEN}`;",  # JS template literal
        "secret = '{0}'.format(value)",  # str.format placeholder
        "x = 1",
    ],
)
def test_non_secrets(line: str) -> None:
    assert find_secrets(line) == []


def test_unquoted_values_only_in_env_files() -> None:
    line = f"DB_{f.PASSWORD_KEY.upper()}={f.GENERIC_PASSWORD}"
    assert kinds(line) == []
    assert len(kinds(line, env_style=True)) == 1
    assert len(kinds(f"export {line}  # prod", env_style=True)) == 1


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        (".env", True),
        ("config/.env.production", True),
        ("app.ini", True),
        ("settings.cfg", True),
        ("main.py", False),
        ("environment.py", False),
    ],
)
def test_is_env_file(path: str, expected: bool) -> None:
    assert is_env_file(path) is expected


def test_mask_secret_hides_value_and_length() -> None:
    masked = mask_secret(f.GITHUB_TOKEN)
    assert masked == f.GITHUB_TOKEN[:4] + "********" + f.GITHUB_TOKEN[-4:]
    assert mask_secret("a" * 15) == "aa********aa"
    assert mask_secret("short") == "********"
    assert len(mask_secret("x" * 30)) == len(mask_secret("y" * 300))


def test_redact_replaces_every_secret() -> None:
    text = f"keys {f.AWS_KEY} and {f.STRIPE_KEY} end"
    redacted = redact(text)
    assert f.AWS_KEY not in redacted
    assert f.STRIPE_KEY not in redacted
    assert redacted.startswith("keys ") and redacted.endswith(" end")


def test_entropy_and_placeholders() -> None:
    assert shannon_entropy("") == 0.0
    assert shannon_entropy("aaaa") == 0.0
    assert shannon_entropy(f.GENERIC_PASSWORD) > 3.0
    assert is_placeholder("<your-token>")
    assert is_placeholder("xxxx-xxxx")
    assert not is_placeholder(f.GENERIC_PASSWORD)


def _ctx(tmp_path: Path, name: str, content: str) -> FileContext:
    data = content.encode()
    (tmp_path / name).write_bytes(data)
    info = FileInfo(path=name, size_bytes=len(data), language=detect_language(name))
    return FileContext(tmp_path, info, CheckConfig())


def test_secret_check_findings_are_masked(tmp_path: Path) -> None:
    ctx = _ctx(tmp_path, "config.py", f"x = 1\nAWS = '{f.AWS_KEY}'\n{f.PRIVATE_KEY_HEADER}\n")
    findings = list(SecretCheck().check(ctx))

    assert [(x.rule_id, x.line, x.severity) for x in findings] == [
        ("RD005", 2, Severity.ERROR),
        ("RD005", 3, Severity.ERROR),
    ]
    assert f.AWS_KEY not in findings[0].message
    assert mask_secret(f.AWS_KEY) in findings[0].message
    assert findings[1].message == "Private key block committed to the repository."


def test_secret_check_env_file(tmp_path: Path) -> None:
    ctx = _ctx(tmp_path, ".env", f"DEBUG=true\nSECRET_KEY={f.GENERIC_PASSWORD}\n")
    [finding] = SecretCheck().check(ctx)
    assert finding.line == 2
    assert f.GENERIC_PASSWORD not in finding.message


def test_todo_notes_are_redacted(tmp_path: Path) -> None:
    from repodoctor.checks import TodoCheck

    ctx = _ctx(tmp_path, "a.py", f"# {f.TODO}: rotate {f.AWS_KEY} soon\n")
    [finding] = TodoCheck().check(ctx)
    assert f.AWS_KEY not in finding.message
    assert "rotate" in finding.message
