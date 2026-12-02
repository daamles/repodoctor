# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Agent skill in `skills/repodoctor/SKILL.md`: tells coding agents (Claude Code
  and others) when to run RepoDoctor, how to explain findings and how to handle
  leaked secrets safely. Tests keep it in sync with the rules, CLI options and
  MCP tools.

### Fixed

- `repodoctor` no longer crashes with `UnicodeEncodeError` on Windows when its
  output is redirected to a file, a pipe or a CI log.
- `examples/make_demo.py --project DIR` keeps the demo project so it can be
  scanned by hand.

## [0.1.0] - 2026-10-31

First public release.

### Added

- `repodoctor scan` command with a Rich terminal report: languages, largest
  files, findings and a verdict line.
- Language detection for Python, PHP and JavaScript.
- Full `.gitignore` support (nested files, negation, anchoring, `**`) plus
  `.git/info/exclude`; well-known noise directories are always pruned.
- Rules `RD001` large-file, `RD002` todo-comment, `RD003` long-line,
  `RD004` long-file and `RD005` hardcoded-secret.
- Secret detection for AWS, GitHub, Stripe, Slack, Google, OpenAI and
  Anthropic keys, private keys, database URLs, JWTs and generic assignments,
  with masking in every output.
- Inline suppression with `repodoctor: ignore` and `repodoctor: ignore-file`.
- JSON and Markdown reports (`--format`, `--output`).
- `--fail-on` exit-code control for CI.
- `repodoctor rules` command.
- Read-only MCP server (`repodoctor mcp`) with `scan_repository`,
  `get_report` and `list_findings`, confined to allowed roots.
