# 🤖 AGENTS.md — Autonomous AI Agent Guide

Operational manual and architectural reference for autonomous AI agents working on **Bluesky Deleter (`bdel`)**.

---

## 1. 🎯 Mission & Architecture

`bluesky-deleter` (`bdel`) is a minimal, single-command Python CLI for pruning Bluesky posts, replies, reposts, and likes safely using date/retention criteria.

### Module Layout
- **`src/cli.py`:** Lazy-loaded single-command Typer CLI (`bdel`), ephemeral credential resolution (`BLUESKY_APP_PASSWORD` / `getpass`), secret redaction, and `BdelError` boundary.
- **`src/runner.py`:** Lightweight workflow orchestrator (`plan_deletion`, `execute_deletion_plan`, `run_deletion_workflow`) returning `DeletionStats`.
- **`src/criteria/`:** Pure filtering engine (`engine.py`) parsing UTC dates, record types, retention cutoffs, and pinned-post protections into `DeletionPlan`.
- **`src/client/`:** `httpx`-based AT Protocol XRPC client (`atproto.py`) handling session login/refresh, `listRecords` pagination, TID timestamp fallback, `applyWrites` batch deletes + `deleteRecord` fallback, and `429` backoff.
- **`src/domain/`:** Pure frozen dataclasses (`models.py`) and typed exceptions (`exceptions.py`).
- **`src/presentation/`:** Semantic `CUSTOM_THEME` (`console.py`) and 80-column `box.ROUNDED` Rich views (`views.py`).
- **`src/security.py` & `src/version.py`:** Secret/DID/path scanner (`--files-only`, `--staged`, `--history`) and CalVer (`YYYY.MM.NNN`) manager.

---

## 2. 🛠️ Technology Stack

| Component | Technology | Role |
| :--- | :--- | :--- |
| **Runtime** | Python 3.14+ | Native `X \| Y` unions, `StrEnum`, frozen dataclasses |
| **HTTP Client** | `httpx` | Synchronous XRPC calls and offline `MockTransport` tests |
| **CLI & UI** | `typer` & `rich` | Single-command CLI and 80-column `ROUNDED` console views |
| **Quality** | `pytest`, `ruff`, `pre-commit` | Automated tests, lint/format, CalVer + security hooks |

---

## 3. 🤖 Autonomous Agent Directives

1. **Privacy & Secret Hygiene:** Never commit App Passwords, JWTs, real `did:plc:` IDs, or local paths; use synthetic identifiers (`alice.test.invalid`, `did:plc:000000000000000000000001`, `test-pass-1234-5678`) and verify with `python -m src.security`.
2. **Dry-Run & Redaction Invariants:** Keep `execute=False` as the default everywhere, protect pinned posts by default, and scrub credentials from all logs/errors.
3. **English Codebase & Strict Typing:** Write code, comments, docstrings, and tests in English with strict Python 3.14+ type hints (`X | Y`); avoid bare `Any`.
4. **Domain Exceptions:** Raise typed `BdelError` subclasses (`AuthError`, `ApiError`, `RateLimitError`, `ValidationError`) rather than leaking raw tracebacks.
5. **80-Column Rich UI:** Use only semantic `CUSTOM_THEME` tokens in `src/presentation/views.py` (`box.ROUNDED`, `no_wrap=True` on numeric/date/type columns, max 80 chars wide).
6. **Tests & Quality Gates:** Add tests in `tests/` for every change and keep `.venv/bin/ruff check .`, `.venv/bin/ruff format --check .`, `.venv/bin/pytest`, and `.venv/bin/python -m src.version check` green.
7. **Conventional Commits & CalVer:** Use Conventional Commits (`feat:`, `fix:`, `docs:`, `refactor:`) and run `.venv/bin/python -m src.version bump` on each commit.
8. **README & Backlog Sync:** Keep `README.md` aligned with CLI changes and remove completed tasks from [`BACKLOG.md`](BACKLOG.md) (max 2 pending tasks per category).
