<p align="center">
  <img src="https://cdn.jsdelivr.net/gh/ZlHou/doc-link-hygiene@main/skills/doc-link-hygiene/assets/icon-readme.png" alt="doc-link-hygiene icon" width="128" height="128" />
</p>

<p align="center">
  <a href="README.md">中文</a> | English
</p>

<h1 align="center">Doc Link Hygiene (v1.0.1)</h1>

<p align="center">
  <a href="https://www.npmjs.com/package/doc-link-hygiene"><img src="https://img.shields.io/npm/v/doc-link-hygiene?style=flat-square&color=0969da" alt="npm version" height="20" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-0969da?style=flat-square" alt="license" height="20" /></a>
  <a href="https://github.com/ZlHou/doc-link-hygiene/commits/main"><img src="https://img.shields.io/github/last-commit/ZlHou/doc-link-hygiene?style=flat-square&color=8250df" alt="last commit" height="20" /></a>
  <br />
  <img src="https://img.shields.io/badge/dependencies-0-1a7f37?style=flat-square" alt="zero dependencies" height="20" />
  <img src="https://img.shields.io/badge/DSH-59%2F59%20versions-0969da?style=flat-square" alt="DSH compatibility" height="20" />
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-57606a?style=flat-square" alt="supported platforms" height="20" />
  <a href="https://dsh-plugin.org/plugins/zlhou/doc-link-hygiene"><img src="https://dsh-plugin.org/badges/listed.svg" alt="Listed on dsh-plugin.org" height="20" /></a>
</p>

A zero-dependency, filesystem-first, **read-only documentation consistency and dead-link checker** plugin / Agent Skill (works with or without Git). Catches cross-manifest version drift, broken local links and heading anchors, missing or oversized images (including the DSH `256 KiB` icon limit), bilingual README drift, and common Markdown formatting issues.

**Compatible with**: DeepSeek Harness (**DSH**), **OpenClaw**, **Claude Code**, **Codex**, **Antigravity (`agy`)**, and **OpenCode**.

## Trust Signals

| Signal | Details |
| --- | --- |
| **Install command** | DSH: `dsh plugin add doc-link-hygiene` (or target a profile: `dsh plugin --profile web add doc-link-hygiene`)<br>OpenClaw: `openclaw plugins install npm:doc-link-hygiene` |
| **Supported profiles** | Any DSH profile mounting `ctx.skills` (e.g. `web`, `headless`, `default`, or custom profiles); contributes only this skill without modifying other plugins |
| **License** | [MIT](LICENSE) |
| **Security & dependencies** | **Zero runtime dependencies**, no install-time build scripts, unminified readable code |
| **Permissions** | - DSH / OpenClaw plugin runtime: **no filesystem reads/writes, no network requests, no subprocesses, and no environment variable reads**; registers static skill instructions only<br>- Checker script [check_doc_links.py](skills/doc-link-hygiene/scripts/check_doc_links.py): **offline & read-only** by default; only performs HTTP requests when `--check-external` is explicitly passed |
| **Screenshots** | Headless skill/rules bundle with no custom Web UI panels (the plugin marketplace icon is shown above, 37 KiB ≤ 256 KiB) |
| **Compatibility notes** | - DSH: tested **59 versions** (up to `0.4.1-alpha.2`), **59 / 59 passed completely** (4 superseded broken upstream prereleases skipped: `0.0.1-rc.1`, `0.0.1-rc.2`, `0.1.6-alpha.1`, `0.2.3-alpha.1`, all fixed in subsequent releases)<br>- OpenClaw: native `openclaw.plugin.json` manifest + `lib/openclaw.js` (`skills: ["./skills"]`)<br>- Checker script: Windows / Linux / macOS, stdlib-only Python |

## Installation

### Option 1: Install via Agent Conversation (Recommended)

Send the following prompt to your AI agent (DSH, OpenClaw, Claude Code, Codex, Antigravity, OpenCode, etc.) to install automatically:

```text
Please install the doc-link-hygiene plugin (https://github.com/ZlHou/doc-link-hygiene). If DSH plugins are supported, run `dsh plugin add doc-link-hygiene`; if OpenClaw is used, run `openclaw plugins install npm:doc-link-hygiene`; otherwise install it as a Skill under `.agents/skills/`.
```

### Option 2: Install via npm / CLI

```bash
# Install as a DSH plugin (recommended)
dsh plugin add doc-link-hygiene
# Or target a specific profile
dsh plugin --profile web add doc-link-hygiene

# Install as a native OpenClaw plugin
openclaw plugins install npm:doc-link-hygiene

# Or install the package directly from npm
npm install doc-link-hygiene
```

> DSH users can also open **Plugins → Add plugin** and enter `doc-link-hygiene` or the repository URL.

## Checker Script Usage (Windows / Linux / macOS)

> Note: `--scan`, `--worktree`, `--staged`, and `--check-file` are **mutually exclusive**; pass only one per run.

```bash
# Full scan of the current directory (offline, read-only, works with or without Git)
python3 skills/doc-link-hygiene/scripts/check_doc_links.py

# Output structured JSON report
python3 skills/doc-link-hygiene/scripts/check_doc_links.py --scan path/to/project --json

# Incremental worktree scan (falls back to full scan without Git)
python3 skills/doc-link-hygiene/scripts/check_doc_links.py --worktree

# Git pre-commit hook (checks only staged files)
python3 skills/doc-link-hygiene/scripts/check_doc_links.py --staged

# Single-file check (for PostToolUse hooks)
python3 skills/doc-link-hygiene/scripts/check_doc_links.py --check-file README.md
```

### Rule Severities & Strict Modes

- **Blocking by default (`error`, exit 1)**: `version-drift`, `broken-local-link`, `broken-image`, `icon-too-large`, `unclosed-code-fence`.
- **Warning by default (`warning`, exit 0)**: `readme-version-drift`, `broken-anchor`, `link-backslash`, `image-too-large`, `image-relative-path`, `bilingual-missing-switcher`, `bilingual-link-drift`, `bilingual-version-drift`, `bilingual-section-count`, `table-column-mismatch`, `bare-angle-placeholder`, `broken-external-link` (`--check-external` only).
- **`--strict-bilingual`**: promotes bilingual README sync warnings to `error`.
- **`--strict-all`**: promotes all `warning` rules to `error`.

Exit codes: `0` pass (or warnings only), `1` blocking errors found, `2` missing path or invalid arguments.

## DSH Compatibility

| DSH Version | DSH `engines.node` | Status |
| --- | --- | --- |
| `0.2.3-alpha.4` | `^24.22.3 \|\| >=26.13.1` | pass |
| `0.3.0-rc.4` | `^24.22.3 \|\| >=26.13.1` | pass |
| `0.4.0-alpha.3` (`alpha`) | `^24.22.3 \|\| >=26.13.1` | pass |
| `0.4.0-rc.1` (`latest` / `next`) | `^24.22.3 \|\| >=26.13.1` | pass |

## License

MIT

## DSH Plugin Listing

This project authorizes [DSH Plugin](https://dsh-plugin.org/) (`https://dsh-plugin.org/`) to list this repository and display its plugin information.
