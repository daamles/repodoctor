---
name: repodoctor
description: Read-only health check for a code repository. Use before a commit, push, release or open-source publish, or when the user asks to check a project for leaked secrets, API keys or passwords in code, forgotten work notes, oversized files or hard-to-review code. Runs the RepoDoctor CLI (or its MCP tools), explains findings by severity and guides safe fixes without ever revealing secret values.
summary: Catch leaked API keys and passwords, forgotten notes and oversized files before you push. Read-only, secrets always masked.
version: 0.1.0
tags: [security, secrets, code-quality, git, python, php, javascript]
keywords: [secret scanning, leaked api key, hardcoded password, pre-push check, repository audit, code review, mcp]
use_cases:
  - Check a repository for committed API keys or passwords before pushing to GitHub
  - Give a quick health report on an unfamiliar codebase
  - Review a pull request branch for secrets and leftover notes
  - Add an automated repository check to GitHub Actions
---

# RepoDoctor

RepoDoctor scans a repository **without executing or modifying it** and reports:

- **Hard-coded secrets** (AWS, GitHub, Stripe, Slack, Google, OpenAI and Anthropic keys, private keys, database URL passwords, JWTs, generic `password = "…"` assignments). Values are always masked in its output.
- **Leftover work notes** in comments (TODO, XXX, FIXME, HACK).
- **Oversized files** (over 1 MB) and **hard-to-review code** (lines over 120 characters, files over 1000 lines).

It understands Python, PHP and JavaScript, respects `.gitignore`, and skips binaries, minified bundles and dependency folders such as `node_modules` and `.venv`.

Project: https://github.com/daamles/repodoctor (MIT licensed, made by daamles)

## When to use this skill

Use it when the user:

- is about to commit, push, publish or open-source a project;
- asks whether their code contains passwords, tokens, API keys or other secrets;
- asks for a quick health check or overview of a repository's problems;
- wants an automated repository check in CI.

Do **not** present RepoDoctor as something it is not. It is not an antivirus or malware scanner, it does not check dependencies for known vulnerabilities (suggest `pip-audit`, `npm audit` or Dependabot for that), and it does not test a running application.

## Step 1: Choose how to run it

1. **MCP tools available?** If the tools `scan_repository`, `list_findings` and `get_report` are connected, use them and skip to Step 3. They are read-only and confined to the folders the user allowed.
2. **CLI installed?** Run `repodoctor --version`. If it prints a version, go to Step 2.
3. **Not installed?** Ask the user before installing anything. It needs Python 3.11 or newer. Suggest a virtual environment, then:

   ```bash
   pip install "git+https://github.com/daamles/repodoctor.git"
   ```

   On Windows, if `repodoctor` is not found after installing into a virtual environment, call it as `.venv\Scripts\repodoctor.exe`.

## Step 2: Run the scan

Prefer JSON so you can read the results precisely:

```bash
repodoctor scan <path> --format json
```

Use `.` for the current repository. Exit codes:

| Code | Meaning |
| --- | --- |
| `0` | Scan finished, nothing at or above the failure level (default: warning) |
| `1` | Scan finished **and found problems**. This is a normal result, not a tool failure. |
| `2` | The scan could not run (wrong path, invalid option). Fix the command and retry. |

Useful options:

| Option | Effect |
| --- | --- |
| `--format markdown` | Markdown report, good for pull request comments |
| `--output report.md` | Also write the report to a file (only when the user wants a file) |
| `--fail-on error` | Only error-level findings make the exit code 1 |
| `--no-gitignore` | Also scan files that `.gitignore` excludes |
| `--limit 0` | Show every finding in the terminal view |

`repodoctor rules` lists every rule with its description.

## Step 3: Explain the findings

The JSON report has a `summary` (file counts, languages, findings per severity) and a `findings` list, already sorted worst first. Each finding has `rule_id`, `rule_name`, `severity`, `path`, `line` and a `message`.

| Rule | Name | Severity | What it means | Suggested fix |
| --- | --- | --- | --- | --- |
| RD005 | hardcoded-secret | error / warning | A credential appears to be committed | See "Handling secrets" below |
| RD001 | large-file | warning | File over 1 MB | Remove it, add it to `.gitignore`, or use Git LFS |
| RD002 | todo-comment | warning (FIXME, HACK) / info (TODO, XXX) | Known problem or unfinished work | Fix it or remove the stale note |
| RD004 | long-file | warning | Source file over 1000 lines | Split it into smaller modules when convenient |
| RD003 | long-line | info | Lines over 120 characters | Reformat when convenient; low priority |

Report to the user in this order:

1. One summary line with counts, for example "2 errors, 3 warnings, 1 info in 48 files".
2. Every **error** first, each with `path:line` and one sentence on why it matters.
3. Warnings, grouped by rule when there are many.
4. Info items only as a short count unless the user asks for them.
5. Two or three concrete next steps.

If there are no findings, say so plainly and mention what was checked.

## Handling secrets (most important)

- **Never reveal a secret value.** Do not open the file to read or quote the line, do not echo it, and do not include it in code, commits, logs or your reply. Refer to it only by `path:line` and the masked value RepoDoctor printed.
- **Treat every real secret that was ever pushed as compromised.** Deleting the line is not enough, because it stays in Git history. The first step is always to **revoke or rotate it** in the provider's dashboard (AWS, GitHub, Stripe, and so on).
- Then help the user move it out of the code:
  - store the new value in an environment variable or a `.env` file;
  - add `.env` to `.gitignore`;
  - read it in code, for example `os.environ["API_KEY"]` in Python, `getenv('API_KEY')` in PHP, or `process.env.API_KEY` in JavaScript;
  - commit an `.env.example` with placeholder values so others know which variables exist.
- Removing a secret from Git history rewrites history and affects everyone who cloned the repository. Only point the user to GitHub's guide "Removing sensitive data from a repository" when they ask; never rewrite history yourself without explicit permission. Rotation is what actually protects them.
- If the user says a finding is a test value or a false positive, they can add the comment `repodoctor: ignore` at the end of that line (`# repodoctor: ignore` in Python, `// repodoctor: ignore` in PHP and JavaScript). Suggest this only after they confirm. `repodoctor: ignore-file` within a file's first five lines skips the whole file.

## Rules for the agent

- RepoDoctor itself is read-only. Do not change, delete or move any of the user's files as part of a scan; propose fixes and apply them only when the user agrees.
- Do not install packages, rewrite Git history or push without asking first.
- Findings are leads, not verdicts. Say "possible secret" unless the user confirms it is real.
- Keep reports short and actionable. The user wants to know what to fix first.

## Automating it in GitHub Actions

When the user wants every push checked:

```yaml
- uses: actions/setup-python@v5
  with:
    python-version: "3.12"
- run: pip install "git+https://github.com/daamles/repodoctor.git"
- run: repodoctor scan . --fail-on error
```

`--fail-on error` makes the build fail only for error-level findings such as leaked keys.
