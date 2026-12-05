# 📋 Project Backlog

This document tracks prioritized, actionable tasks to build **Bluesky Deleter (`bdel`)**, formatted for autonomous AI agents to execute cleanly.

> [!IMPORTANT]
> **Strategic Goal & Engineering Invariants:** Build `bluesky-deleter` (`bdel`) as a lightweight, single-command Python CLI to delete Bluesky posts, replies, reposts, and likes based on composable criteria — primarily keeping only the last `N` days (e.g., 90 days) or removing content before a cutoff date. By design, `bdel` stays intentionally minimal: no config files, no subcommand sprawl, and no report or chart exporters — just a crisp Rich console UI, dry-run/preview by default, safe deletion execution, and clear end-of-run stats. Throughout development, all core invariants remain non-negotiable: **dry-run by default** (preview without mutating anything; explicit `--execute` and `y/N` confirmation required to delete), **zero credential/PII leakage** (App Passwords supplied via env var or masked prompt, never persisted or logged, enforced by `src/security.py` and a pre-commit hook), **strict UTC timestamp handling** (with ATProto TID fallback) and **AT Protocol rate-limit resilience** (`applyWrites` batching plus `429`/`Retry-After` backoff), **lean zero-bloat dependencies** (`httpx`, `typer`, `rich`), **strict Python 3.14+ typing** (`X | Y`, dataclasses), **80-column Rich UI** (`CUSTOM_THEME`, `box.ROUNDED`), **CalVer (`YYYY.MM.NNN`)**, **Ruff**, and **Pytest**.

## 📐 Backlog Rules & Conventions

1. **Agent-Ready Descriptions:** Every task must have a brief, concise, and self-contained specification detailing the goal, target components, and acceptance criteria so an independent agent can pick it up immediately.
2. **Categories:** Tasks are organized into seven single-word categories:
   - **`Features`** — Functional capabilities and user-facing enhancements.
   - **`Architecture`** — Structural improvements, domain accuracy, API/data reliability, performance, and test coverage.
   - **`Cohesion`** — Codebase unification, pattern alignment, and shared abstractions.
   - **`Security`** — Privacy enforcement, credential hygiene, vulnerability hardening, and keeping dependencies fully updated.
   - **`Documentation`** — `README.md`, `AGENTS.md`, `CONTRIBUTING.md`, and CLI help strings.
   - **`Simplicity`** — Dead code removal, complexity reduction, and waste elimination.
   - **`Design`** — UX/UI ergonomics and visual polish across console outputs, adhering to best practices with modern, fresh, and cohesive aesthetics.
3. **Capacity Limit:** Maximum **2 tasks per category** at any time (fewer or zero is acceptable; never exceed 2).
4. **Prioritization:** Tasks are explicitly prioritized (`P1` High, `P2` Medium, `P3` Low) both in the summary table and within their category.
5. **Core Priority Rule:** Simplicity, safety invariants (dry-run, confirmation, secret hygiene), and MVP date/retention deletion (`P1`) take strict precedence over optional filters (`P2`/`P3`).
6. **Zero Completed History:** When a task is completed, it must be **removed** from both the summary table and its category section in `BACKLOG.md`.

---

## 📊 Prioritized Task Overview

| ID | Priority | Category | Title | Target Components |
| :--- | :---: | :--- | :--- | :--- |
| `ARCH-1` | `P1` | Architecture | Bootstrap project skeleton, tooling, CalVer & domain models | `pyproject.toml`, `requirements.txt`, `.pre-commit-config.yaml`, `src/version.py`, `src/domain/` |
| `SEC-1` | `P1` | Security | Add secret & privacy scanner (`src/security.py`) with pre-commit hook | `src/security.py`, `.pre-commit-config.yaml`, `tests/test_security.py` |
| `ARCH-2` | `P1` | Architecture | Implement AT Protocol XRPC client (`httpx`) with pagination & rate-limit backoff | `src/client/atproto.py`, `tests/test_client.py` |
| `FEAT-1` | `P1` | Features | Implement date & retention criteria filter (`--keep-days`, `--before`, `--after`) | `src/criteria/engine.py`, `tests/test_criteria.py` |
| `COH-1` | `P1` | Cohesion | Implement dry-run & deletion runner with stats aggregation | `src/runner.py`, `tests/test_runner.py` |
| `DES-1` | `P1` | Design | Build 80-column Rich console views (preview, live progress & stats output) | `src/presentation/console.py`, `src/presentation/views.py`, `tests/test_presentation.py` |
| `SIMP-1` | `P1` | Simplicity | Build single-command Typer CLI (`bdel`) with safe auth & confirmation prompts | `src/cli.py`, `tests/test_cli.py` |
| `DOC-1` | `P1` | Documentation | Author concise `README.md`, `AGENTS.md` & `CONTRIBUTING.md` | `README.md`, `AGENTS.md`, `CONTRIBUTING.md` |
| `FEAT-2` | `P2` | Features | Add optional lightweight filters (`--match-text`, `--exclude-text`, `--max-likes`, `--max-deletes`) | `src/criteria/engine.py`, `src/client/atproto.py`, `src/cli.py`, `tests/test_criteria.py` |

---

## 🚀 Features

### `FEAT-1` `[P1]` — Implement date & retention criteria filter (`--keep-days`, `--before`, `--after`)
- **Goal:** Build the deterministic filtering engine that decides whether each Bluesky record (post, reply, repost, or like) should be kept or deleted based on UTC date/retention rules and pinned-post protection.
- **Target Components:**
  - `src/criteria/__init__.py`, `src/criteria/engine.py`, `tests/test_criteria.py`
- **Acceptance Criteria:**
  1. Support `--keep-days N` (retaining records within the last `N` days relative to an injectable UTC `now` timestamp, e.g., `N = 90`) as well as explicit `--before` and `--after` UTC date/ISO-8601 boundaries, raising `ValidationError` on invalid or contradictory ranges.
  2. Filter by record type (`posts`, `replies` detected via `record.reply`, `reposts`, `likes`, or `all`), and protect the account's pinned post by default (`keep_pinned=True`).
  3. Return a `DeletionPlan` with per-type kept/delete counts and explicit keep/delete reasons, verified by unit tests covering leap years, timezone offsets, exact boundary timestamps, and TID fallback dates.

### `FEAT-2` `[P2]` — Add optional lightweight filters (`--match-text`, `--exclude-text`, `--max-likes`, `--max-deletes`)
- **Goal:** Extend `src/criteria/engine.py` and the CLI with optional content, engagement, and safety-cap filters while avoiding extra API calls when those options are not used.
- **Target Components:**
  - `src/criteria/engine.py`, `src/client/atproto.py`, `src/cli.py`, `tests/test_criteria.py`
- **Acceptance Criteria:**
  1. Add `--match-text` and `--exclude-text` filters supporting case-insensitive substrings or regular expressions.
  2. Add `--max-likes` threshold filtering, triggering lazy batched `getPosts` hydration in `src/client/atproto.py` **only** when `--max-likes` is specified.
  3. Add a `--max-deletes N` safety cap that bounds the number of records deleted in a single run, with unit tests covering filter combinations and cap enforcement.

---

## 🏗️ Architecture

### `ARCH-1` `[P1]` — Bootstrap project skeleton, tooling, CalVer & domain models
- **Goal:** Establish the foundational Python 3.14+ package layout, lean dependencies, Ruff/Pytest/pre-commit setup, CalVer automation, and pure domain models and typed exceptions.
- **Target Components:**
  - `pyproject.toml`, `requirements.txt`, `.pre-commit-config.yaml`, `src/__init__.py`, `src/version.py`, `src/domain/__init__.py`, `src/domain/models.py`, `src/domain/exceptions.py`, `tests/__init__.py`, `tests/test_version.py`, `tests/test_domain.py`
- **Acceptance Criteria:**
  1. Configure `pyproject.toml` (`name = "bluesky-deleter"`, script `bdel = "src.cli:main"`, `requires-python = ">=3.14"`, runtime dependencies `httpx`, `rich`, `typer`, dev dependencies `pytest`, `ruff`, `pre-commit`, Ruff `line-length = 100` and `target-version = "py314"`) and sync `requirements.txt`.
  2. Implement `src/version.py` (`YYYY.MM.NNN` CalVer with `get`, `bump`, `check`, and `hook` actions) and `.pre-commit-config.yaml` (standard hygiene hooks, `ruff-check --fix`, `ruff-format`, and local `calver-version` hook).
  3. Define pure typed dataclasses (`RecordType`, `BlueskyRecord`, `DeletionCriteria`, `DeletionPlan`, `DeletionStats`) in `src/domain/models.py` and typed exceptions (`BdelError`, `AuthError`, `ApiError`, `RateLimitError`, `ValidationError`) in `src/domain/exceptions.py`, verified by unit tests (`ruff check`, `ruff format --check`, `pytest`).

### `ARCH-2` `[P1]` — Implement AT Protocol XRPC client (`httpx`) with pagination & rate-limit backoff
- **Goal:** Build a lean AT Protocol XRPC client using `httpx` to authenticate, paginate user records, parse UTC timestamps accurately, and delete records reliably within Bluesky rate limits.
- **Target Components:**
  - `src/client/__init__.py`, `src/client/atproto.py`, `tests/test_client.py`
- **Acceptance Criteria:**
  1. Implement XRPC calls for `com.atproto.server.createSession`, `refreshSession`, `app.bsky.actor.getProfile` (pinned post URI), paginated `com.atproto.repo.listRecords` (`app.bsky.feed.post`, `app.bsky.feed.like`, `app.bsky.feed.repost`), and batched `com.atproto.repo.applyWrites` deletes with per-record `deleteRecord` fallback on partial failure.
  2. Parse `createdAt` timestamps strictly to timezone-aware UTC `datetime` objects, falling back to decoding the ATProto record key TID timestamp when `createdAt` is absent or malformed.
  3. Handle HTTP `429`, `Retry-After`, and `RateLimit-Reset` headers with bounded exponential backoff + jitter, verified offline using `httpx.MockTransport` unit tests.

---

## 🔗 Cohesion

### `COH-1` `[P1]` — Implement dry-run & deletion runner with stats aggregation
- **Goal:** Orchestrate the fetch -> filter -> dry-run/delete workflow cleanly in one lightweight runner module without unnecessary service abstractions or disk-persistence clutter.
- **Target Components:**
  - `src/runner.py`, `tests/test_runner.py`
- **Acceptance Criteria:**
  1. Implement `run_deletion_workflow()` orchestrating client fetch, criteria evaluation into a `DeletionPlan`, and (only when `execute=True`) batched deletion via `src/client/atproto.py`, enforcing **dry-run by default** (`execute=False`).
  2. Support optional progress callbacks for fetch and delete phases so the CLI/UI stays cleanly decoupled from API pagination and batch loops.
  3. Return `DeletionStats` capturing scanned, kept, protected (pinned), targeted/deleted, failed counts, per-`RecordType` breakdowns, and elapsed duration in seconds, verified with mocked client unit tests.

---

## 🛡️ Security

### `SEC-1` `[P1]` — Add secret & privacy scanner (`src/security.py`) with pre-commit hook
- **Goal:** Prevent accidental leakage of Bluesky App Passwords, session JWTs, real `did:plc:` identifiers, private tokens, or local filesystem paths in tracked files, staged diffs, or git history.
- **Target Components:**
  - `src/security.py`, `.pre-commit-config.yaml`, `tests/test_security.py`
- **Acceptance Criteria:**
  1. Implement `src/security.py` supporting `--files-only`, `--staged`, `--scan <path>`, and `--history` modes to detect Bluesky App Passwords (`xxxx-xxxx-xxxx-xxxx`), JWT tokens (`eyJ...`), generic API/auth tokens, private keys, absolute local paths (`/Users/...`, `/home/...`, `file:///`), and non-synthetic `did:plc:` identifiers.
  2. Enforce a strict synthetic allowlist for docs and tests (e.g., `alice.test.invalid`, `did:plc:000000000000000000000001`), exiting with code `1` on any violation.
  3. Register `privacy-secret-checker` in `.pre-commit-config.yaml` and cover all patterns, exemptions, and false-positive guards with unit tests.

---

## 📚 Documentation

### `DOC-1` `[P1]` — Author concise `README.md`, `AGENTS.md` & `CONTRIBUTING.md`
- **Goal:** Provide clear, minimal repository documentation with badges, terminal output preview, quick-start usage, contributor checks, and autonomous agent guidelines.
- **Target Components:**
  - `README.md`, `AGENTS.md`, `CONTRIBUTING.md`
- **Acceptance Criteria:**
  1. Author `README.md` with shield badges (Python, CalVer `version`, Typer, Rich, httpx, Ruff, Pre-commit, MIT), an 80-column terminal preview (dry-run + stats), brief App Password setup, Quick Start examples (`bdel --keep-days 90`, `bdel --keep-days 90 --execute`), option table, and links to `AGENTS.md`, `CONTRIBUTING.md`, and `BACKLOG.md` (using only synthetic handles like `alice.test.invalid`).
  2. Author concise `AGENTS.md` documenting the minimal module layout, safety invariants (dry-run default, secret redaction), and agent directives (typing, Ruff, Pytest, `src.security`, CalVer, backlog sync).
  3. Author `CONTRIBUTING.md` documenting dev setup, Ruff/Pytest commands, Conventional Commits, CalVer (`python3 -m src.version bump`), and `src.security`.

---

## 🧹 Simplicity

### `SIMP-1` `[P1]` — Build single-command Typer CLI (`bdel`) with safe auth & confirmation prompts
- **Goal:** Deliver a sleek, single-command Typer CLI entry point in `src/cli.py` with zero subcommand or config-file clutter, safe ephemeral credential handling, and clean error reporting.
- **Target Components:**
  - `src/cli.py`, `tests/test_cli.py`
- **Acceptance Criteria:**
  1. Expose a single root Typer command `bdel` (plus `-V`/`--version` and `-h`/`--help`) accepting `--handle` (`BLUESKY_HANDLE`), `--keep-days`, `--before`, `--after`, `--types`, `--keep-pinned`/`--no-keep-pinned`, `--execute`, and `--yes`, using lazy imports so `--help`/`--version` stay fast.
  2. Resolve App Passwords strictly from `BLUESKY_APP_PASSWORD` or an interactive masked `getpass` prompt (never persisted to disk and always redacted from exceptions/output), and require an interactive `y/N` confirmation before deleting when `--execute` is passed without `--yes`.
  3. Wrap execution in a clean `BdelError` boundary formatting errors concisely with exit code `1` (exit code `0` on dry-run, aborted prompt, or completed deletion) and verify all flows with Typer's `CliRunner` in `tests/test_cli.py`.

---

## 🎨 Design

### `DES-1` `[P1]` — Build 80-column Rich console views (preview, live progress & stats output)
- **Goal:** Craft a clean, modern 80-column Rich terminal UI with semantic theme tokens, `box.ROUNDED` panels/tables, a scannable dry-run preview, live progress bars, and a crisp deletion stats summary.
- **Target Components:**
  - `src/presentation/__init__.py`, `src/presentation/console.py`, `src/presentation/views.py`, `tests/test_presentation.py`
- **Acceptance Criteria:**
  1. Define `CUSTOM_THEME` in `src/presentation/console.py` with semantic tokens (`info`, `warning`, `danger`, `success`, `metric`, `dimmed`, `panel.border`, `table.header`) and use zero raw color literals in `src/presentation/views.py`.
  2. Render all views strictly within 80 columns using `box.ROUNDED` and `no_wrap=True` on counts/dates/types: (a) dry-run preview panel with criteria summary, per-type kept vs. to-delete table, and sample target records; (b) live Rich progress bar during record fetching and deletion; and (c) final stats summary panel (scanned, kept, protected, deleted, failed, elapsed time).
  3. Verify all views (including zero-match, dry-run, and execute stats states) render cleanly at 80-column console width in `tests/test_presentation.py`.
