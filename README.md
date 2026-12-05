# 🦋 Bluesky Deleter (`bdel`)

> Minimal, dry-run-first Python CLI to prune Bluesky posts, replies, reposts, and likes by date and retention criteria.

[![Python](https://img.shields.io/badge/Python-3.14+-3776AB?style=flat&logo=python&logoColor=white)](https://www.python.org/)
[![Version](https://img.shields.io/badge/version-2026.12.009-blue.svg)](pyproject.toml)
[![CLI Framework](https://img.shields.io/badge/CLI-Typer-009688?style=flat)](https://typer.tiangolo.com/)
[![Terminal UI](https://img.shields.io/badge/UI-Rich-E9573F?style=flat)](https://rich.readthedocs.io/)
[![HTTP Client](https://img.shields.io/badge/HTTP-httpx-4A5568?style=flat)](https://www.python-httpx.org/)
[![Code Style: Ruff](https://img.shields.io/badge/Code%20Style-Ruff-000000?style=flat&logo=ruff&logoColor=white)](https://astral.sh/ruff)
[![Pre-commit](https://img.shields.io/badge/Pre--commit-Enabled-brightgreen?style=flat&logo=pre-commit&logoColor=white)](https://pre-commit.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green?style=flat)](LICENSE)

`bluesky-deleter` (`bdel`) keeps your Bluesky account clean with a single focused command: preview what falls outside your retention window (dry-run by default), confirm interactively, and delete safely with rate-limit backoff and stats output.

📚 **Project Docs:** [Backlog](BACKLOG.md) · [Contributor Guide](CONTRIBUTING.md) · [AI Agent Guide](AGENTS.md)

---

## ✨ Key Features

- **🛡️ Dry-Run by Default:** Previews every matching post, reply, repost, and like before touching remote state (`--execute` + `y/N` confirmation required to delete).
- **📅 Date & Retention Rules:** Keep only the last `N` days (`--keep-days 90`) or target explicit UTC `--before` / `--after` boundaries with AT Protocol TID timestamp fallback.
- **📌 Pinned Post Protection:** Preserves your pinned post automatically unless `--no-keep-pinned` is passed.
- **⚡ Rate-Limit Resilient:** Uses batched `com.atproto.repo.applyWrites` deletes (with per-record fallback) and `429` / `Retry-After` backoff via `httpx`.
- **🖥️ 80-Column Rich UI:** Crisp `ROUNDED` tables, live progress bars, and clear post-run stats.

---

## 🖥️ Terminal Preview

```text
╭──────────────────────────────── bdel Preview ────────────────────────────────╮
│ DRY-RUN PREVIEW  @alice.test.invalid                                         │
│ keep-days=90 · cutoff=2026-09-06 · types=posts,replies,reposts,likes · pinn… │
│ Scanned: 240   Delete: 182   Keep: 58   Protected: 1                         │
╰──────────────────────────────────────────────────────────────────────────────╯
╭──────────────────────────────────────────────────────────────────────────────╮
│ Type      Kept   Delete   Total                                              │
│ posts       18       64      82                                              │
│ replies     12       58      70                                              │
│ reposts     10       24      34                                              │
│ likes       18       36      54                                              │
│ TOTAL       58      182     240                                              │
╰──────────────────────────────────────────────────────────────────────────────╯
╭───────────────────────────────── bdel Stats ─────────────────────────────────╮
│ DRY-RUN COMPLETE  @alice.test.invalid                                        │
│ Scanned: 240   Kept: 58   Protected: 1                                       │
│ Targeted: 182   Failed: 0   Elapsed: 1.42s                                   │
│ Dry-run only: re-run with --execute to delete targeted records.              │
╰──────────────────────────────────────────────────────────────────────────────╯
```

---

## ⚡ Quick Start

### 1. Installation
```bash
git clone https://github.com/marcosDLCS/bluesky-deleter.git
cd bluesky-deleter
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

### 2. Create a Bluesky App Password
Generate an App Password in Bluesky (**Settings → Privacy and security → App passwords**) rather than using your main account password. Pass credentials via environment variables or let `bdel` prompt securely with masked input (credentials are never saved to disk):

```bash
export BLUESKY_HANDLE="alice.test.invalid"
export BLUESKY_APP_PASSWORD="xxxx-xxxx-xxxx-xxxx"
```

### 3. Preview & Delete
```bash
# Dry-run preview: keep only the last 90 days (deletes nothing)
bdel --keep-days 90

# Execute deletion for records older than 90 days (asks y/N confirmation)
bdel --keep-days 90 --execute

# Delete only likes and reposts before a UTC cutoff date without prompt
bdel --before 2026-01-01 --types likes,reposts --execute --yes
```

---

## 📖 CLI Options

| Option | Short | Env Var | Description | Default |
| :--- | :---: | :--- | :--- | :--- |
| `--handle` | `-u` | `BLUESKY_HANDLE` | Bluesky handle or DID | Required |
| `--pds` | — | `BLUESKY_PDS` | AT Protocol PDS base URL | `https://bsky.social` |
| `--keep-days` | `-d` | — | Keep records within the last `N` days | `None` |
| `--before` | — | — | Delete records strictly before UTC date | `None` |
| `--after` | — | — | Delete records on or after UTC date | `None` |
| `--types` | `-t` | — | `posts,replies,reposts,likes` or `all` | `all` |
| `--keep-pinned` | — | — | Protect pinned post (`--no-keep-pinned` disables) | `True` |
| `--match-text` | — | — | Only delete records matching substring/regex | `None` |
| `--exclude-text` | — | — | Keep records matching substring/regex | `None` |
| `--max-likes` | — | — | Only delete posts/replies with likes ≤ `N` | `None` |
| `--max-deletes` | — | — | Cap deletions to at most `N` records per run | `None` |
| `--execute` | — | — | Execute remote deletions (default is dry-run) | `False` |
| `--yes` | `-y` | — | Skip interactive `y/N` confirmation | `False` |
| `--version` | `-V` | — | Show CalVer version and exit | — |
