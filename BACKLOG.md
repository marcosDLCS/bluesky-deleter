# 📋 Project Backlog

This document tracks prioritized, actionable tasks to build **Bluesky Deleter (`bdel`)**, formatted for autonomous AI agents to execute cleanly.

> [!IMPORTANT]
> **Strategic Goal & Engineering Invariants:** Build `bluesky-deleter` (`bdel`) as a fast, safe, minimal, and cohesive standalone Python CLI with clean layered boundaries, modern 80-column Rich craft, and bilingual EN/ES parity. Its primary purpose is deleting Bluesky posts, replies, reposts, and likes based on composable criteria — starting with retention and date cutoffs (e.g., removing content before a cutoff date or keeping only the last 90 days) and extending to keywords, media, engagement thresholds, and allowlists. Throughout development, all core invariants remain non-negotiable: **dry-run by default** (zero accidental deletion; explicit `--execute` and confirmation required), **pre-delete local backup** (JSONL archive in `.backup/` before issuing remote deletes), **zero credential/PII leakage** (App Passwords and JWTs never persisted in `.bdel_config.json` or tracked files, enforced by `src/security.py` and a pre-commit hook), **strict UTC timestamp handling** (with ATProto TID fallback) and **AT Protocol rate-limit resilience** (`applyWrites` batching plus `429`/`Retry-After` backoff), **lean zero-bloat dependencies** (`httpx`, `typer`, `rich` — no heavy SDK or plotting bloat), **strict Python 3.14+ typing** (`X | Y`, dataclasses), **80-column Rich UI** (`CUSTOM_THEME`, `box.ROUNDED`), **bilingual EN/ES parity**, **CalVer (`YYYY.MM.NNN`)**, **Ruff**, and **Pytest**.

## 📐 Backlog Rules & Conventions

1. **Agent-Ready Descriptions:** Every task must have a brief, concise, and self-contained specification detailing the goal, target components, and acceptance criteria so an independent agent can pick it up immediately.
2. **Categories:** Tasks are organized into seven single-word categories:
   - **`Features`** — Functional capabilities and user-facing enhancements.
   - **`Architecture`** — Structural improvements, domain accuracy, API/data reliability, performance, and test coverage.
   - **`Cohesion`** — Codebase unification, pattern alignment, and shared abstractions.
   - **`Security`** — Privacy enforcement, credential hygiene, vulnerability hardening, and keeping dependencies fully updated.
   - **`Documentation`** — `README.md`, `AGENTS.md`, `CONTRIBUTING.md`, and CLI help strings.
   - **`Simplicity`** — Dead code removal, complexity reduction, and waste elimination.
   - **`Design`** — UX/UI ergonomics, visual polish across console outputs, reports, and documentation, adhering to best practices with modern, fresh, and cohesive aesthetics.
3. **Capacity Limit:** Maximum **2 tasks per category** at any time (fewer or zero is acceptable; never exceed 2).
4. **Prioritization:** Tasks are explicitly prioritized (`P1` High, `P2` Medium, `P3` Low) both in the summary table and within their category.
5. **Core Priority Rule:** Core architecture, safety invariants (dry-run, backups, secret hygiene), and MVP date/retention deletion (`P1`) take strict precedence over extended filtering and automation enhancements (`P2`/`P3`).
6. **Zero Completed History:** When a task is completed, it must be **removed** from both the summary table and its category section in `BACKLOG.md`.

---

## 📊 Prioritized Task Overview

| ID | Priority | Category | Title | Target Components |
| :--- | :---: | :--- | :--- | :--- |
| `ARCH-1` | `P1` | Architecture | Bootstrap project skeleton, tooling, CalVer & domain core | `pyproject.toml`, `requirements.txt`, `.pre-commit-config.yaml`, `src/version.py`, `src/domain/` |
| `SEC-1` | `P1` | Security | Build privacy, secret & handle anonymization scanner (`src/security.py`) | `src/security.py`, `.pre-commit-config.yaml`, `tests/test_security.py` |
| `COH-1` | `P1` | Cohesion | Build persistent config (`.bdel_config.json`), workspace init & EN/ES i18n | `src/config.py`, `src/i18n.py`, `tests/test_config.py`, `tests/test_i18n.py` |
| `ARCH-2` | `P1` | Architecture | Implement AT Protocol XRPC client with auth, pagination & rate-limit backoff | `src/client/atproto.py`, `src/client/rate_limiter.py`, `tests/test_client.py` |
| `FEAT-1` | `P1` | Features | Core date & retention criteria engine (`--keep-days`, `--before`, `--after`) | `src/criteria/engine.py`, `tests/test_criteria.py` |
| `COH-2` | `P1` | Cohesion | Implement application services (`Doctor`, `Preview`, `Deletion`) & backup/audit export | `src/services/`, `src/presentation/export.py`, `tests/test_services.py`, `tests/test_export.py` |
| `DES-1` | `P1` | Design | Build semantic `CUSTOM_THEME` & 80-column Rich terminal views (`ROUNDED` UI) | `src/presentation/console.py`, `src/presentation/views/`, `tests/test_presentation.py` |
| `SIMP-1` | `P1` | Simplicity | Build minimal config-first Typer CLI (`init`, `config`, `doctor`, `preview`, `delete`, `clean`) | `src/cli.py`, `tests/test_cli.py` |
| `DOC-1` | `P1` | Documentation | Author `AGENTS.md`, `CONTRIBUTING.md` & concise `README.md` | `AGENTS.md`, `CONTRIBUTING.md`, `README.md` |
| `SEC-2` | `P2` | Security | Harden credential handling, redacted logging & destructive confirmation guards | `src/client/auth.py`, `src/cli.py`, `src/services/deletion_service.py`, `tests/test_security.py` |
| `FEAT-2` | `P2` | Features | Extended criteria filters (keywords, regex, media, engagement & allowlist) | `src/criteria/engine.py`, `src/criteria/allowlist.py`, `src/domain/models.py`, `tests/test_criteria.py` |
| `DES-2` | `P2` | Design | Add period distribution bar charts in preview & optional native SVG audit charts | `src/presentation/charts.py`, `src/presentation/views/preview.py`, `src/presentation/export.py` |
| `SIMP-2` | `P3` | Simplicity | Add non-interactive automation (`--json`, exit codes), E2E tests & bloat audit | `src/cli.py`, `src/services/`, `tests/test_cli.py`, `tests/test_integration.py` |

---

## 🚀 Features

### `FEAT-1` `[P1]` — Core date & retention criteria engine (`--keep-days`, `--before`, `--after`)
- **Goal:** Implement the deterministic filtering engine that decides whether each fetched Bluesky record (post, reply, repost, or like) should be kept or deleted based on UTC date/retention rules and safety protections.
- **Target Components:**
  - `src/criteria/__init__.py`, `src/criteria/engine.py`, `tests/test_criteria.py`
- **Acceptance Criteria:**
  1. Support `--keep-days N` (retaining records within the last `N` days relative to an injectable UTC `now` timestamp, e.g., `N = 90`) as well as explicit `--before` and `--after` UTC date/ISO-8601 boundaries, rejecting invalid or contradictory ranges with `ValidationError`.
  2. Filter cleanly by record type (`posts`, `replies` detected via `record.reply`, `reposts`, `likes`, or `all`), and enforce pinned-post protection (`keep_pinned=True` by default) so a user's pinned post is never deleted unintentionally.
  3. Tag every evaluated record in `DeletionPlan` with an explicit human-readable keep/delete reason and pass comprehensive unit tests covering leap years, timezone offsets, exact boundary timestamps, and TID fallback dates.

### `FEAT-2` `[P2]` — Extended criteria filters (keywords, regex, media, engagement & allowlist)
- **Goal:** Expand `src/criteria/` beyond date/retention rules so users can refine cleanup targets by text content, media attachments, engagement thresholds, and protected record allowlists without unnecessary API calls when those filters are unused.
- **Target Components:**
  - `src/criteria/engine.py`, `src/criteria/allowlist.py`, `src/domain/models.py`, `tests/test_criteria.py`
- **Acceptance Criteria:**
  1. Add `--match-text` and `--exclude-text` filters supporting both case-insensitive substrings and regular expressions, plus `--only-media` / `--no-media` checks across embeds (`images`, `video`, `external`, `recordWithMedia`).
  2. Add `--max-likes` and `--max-reposts` thresholds, triggering lazy batched `getPosts` hydration in the client/service layer **only** when engagement filters are active.
  3. Support `--allowlist` pointing to a text/JSON file of protected `at://` URIs or `rkey` values (`src/criteria/allowlist.py`) that are always preserved, with unit tests for every filter combination and precedence rule.

---

## 🏗️ Architecture

### `ARCH-1` `[P1]` — Bootstrap project skeleton, tooling, CalVer & domain core
- **Goal:** Establish the foundational Python 3.14+ package layout, lean dependencies, code quality tooling, CalVer automation, and pure domain models and typed exceptions.
- **Target Components:**
  - `pyproject.toml`, `requirements.txt`, `.pre-commit-config.yaml`, `.gitignore`, `src/__init__.py`, `src/version.py`, `src/domain/__init__.py`, `src/domain/models.py`, `src/domain/exceptions.py`, `tests/__init__.py`, `tests/test_version.py`, `tests/test_domain.py`
- **Acceptance Criteria:**
  1. Configure `pyproject.toml` (`name = "bluesky-deleter"`, script `bdel = "src.cli:main"`, `requires-python = ">=3.14"`, runtime dependencies `httpx`, `rich`, `typer`, dev dependencies `pytest`, `ruff`, `pre-commit`, Ruff `line-length = 100` and `target-version = "py314"`), sync `requirements.txt`, and update `.gitignore` to ignore `.backup/`, `.output/`, and `.bdel_config.json`.
  2. Implement `src/version.py` (`YYYY.MM.NNN` CalVer with `get`, `bump`, `check`, and `hook` CLI actions) and `.pre-commit-config.yaml` (standard hygiene hooks, `ruff-check --fix`, `ruff-format`, and local `calver-version` hook).
  3. Define pure typed dataclasses (`RecordType`, `BlueskyRecord`, `DeletionCriteria`, `DeletionPlan`, `DeletionResult`, `AccountSession`) in `src/domain/models.py` and typed exceptions (`BdelError`, `AuthError`, `ApiError`, `RateLimitError`, `ValidationError`, `ConfigError`, `BackupError`) in `src/domain/exceptions.py`, verified by unit tests (`ruff check`, `ruff format --check`, `pytest`).

### `ARCH-2` `[P1]` — Implement AT Protocol XRPC client with auth, pagination & rate-limit backoff
- **Goal:** Build a lean, dependency-light AT Protocol XRPC client using `httpx` capable of authenticating, paginating all user collections, resolving timestamps accurately, and deleting records reliably within Bluesky rate limits.
- **Target Components:**
  - `src/client/__init__.py`, `src/client/atproto.py`, `src/client/rate_limiter.py`, `tests/test_client.py`
- **Acceptance Criteria:**
  1. Implement XRPC calls for `com.atproto.server.createSession`, `refreshSession`, `app.bsky.actor.getProfile` (pinned post URI), paginated `com.atproto.repo.listRecords` (`app.bsky.feed.post`, `app.bsky.feed.like`, `app.bsky.feed.repost`), batched 25-URI `app.bsky.feed.getPosts`, and batched `com.atproto.repo.applyWrites` deletes with per-record `deleteRecord` fallback on partial failure.
  2. Parse `createdAt` timestamps strictly to timezone-aware UTC `datetime` objects, falling back to decoding the ATProto record key TID timestamp when `createdAt` is absent or malformed.
  3. Implement `RateLimiter` handling HTTP `429`, `Retry-After`, and `RateLimit-Reset` headers with bounded exponential backoff + jitter, verified offline using `httpx.MockTransport` unit tests.

---

## 🔗 Cohesion

### `COH-1` `[P1]` — Build persistent config (`.bdel_config.json`), workspace init & EN/ES i18n
- **Goal:** Centralize workspace paths, persistent user preferences, and bilingual English/Spanish message catalogs into cohesive `src/config.py` and `src/i18n.py` modules.
- **Target Components:**
  - `src/config.py`, `src/i18n.py`, `tests/test_config.py`, `tests/test_i18n.py`
- **Acceptance Criteria:**
  1. Implement `AppConfig` and helpers (`load_config`, `save_config`, `ensure_directories`, `is_initialized`, `mark_initialized`, `clear_output_directory`) targeting `.bdel_config.json`, `.backup/`, and `.output/`, explicitly refusing to serialize or persist App Passwords or JWT tokens.
  2. Implement `src/i18n.py` with structured namespaces (`app`, `cli`, `config`, `doctor`, `preview`, `delete`, `export`, `errors`) and a strict `t(key, lang=...)` lookup helper.
  3. Add unit tests verifying config round-trips, directory initialization, and 100% EN/ES key parity with placeholder consistency.

### `COH-2` `[P1]` — Implement application services (`Doctor`, `Preview`, `Deletion`) & backup/audit export
- **Goal:** Decouple all Bluesky workflows from the CLI via typed application services and implement mandatory pre-delete backups plus clean `.output/` audit reports.
- **Target Components:**
  - `src/services/__init__.py`, `src/services/doctor_service.py`, `src/services/preview_service.py`, `src/services/deletion_service.py`, `src/presentation/__init__.py`, `src/presentation/export.py`, `tests/test_services.py`, `tests/test_export.py`
- **Acceptance Criteria:**
  1. Implement `DoctorService`, `PreviewService`, and `DeletionService` with frozen Request/Response DTOs, enforcing **dry-run by default** (`execute=False`) so remote writes never occur unless explicitly requested.
  2. Before executing any remote delete in `DeletionService`, write a timestamped JSONL backup snapshot of all targeted records to `.backup/` via `src/presentation/export.py`, raising `BackupError` and aborting deletion if the backup fails (unless explicitly bypassed with `--no-backup`).
  3. Export concise timestamped Markdown, JSON, or CSV audit reports to `.output/` (listing kept/deleted counts, criteria summary, and failed/skipped records), verified by unit tests with mocked client and `tmp_path`.

---

## 🛡️ Security

### `SEC-1` `[P1]` — Build privacy, secret & handle anonymization scanner (`src/security.py`)
- **Goal:** Prevent accidental leakage of Bluesky App Passwords, session JWTs, real `did:plc:` identifiers, private handles, or local filesystem paths in workspace files, staged diffs, or git history.
- **Target Components:**
  - `src/security.py`, `.pre-commit-config.yaml`, `tests/test_security.py`
- **Acceptance Criteria:**
  1. Implement `src/security.py` supporting `--files-only`, `--staged`, `--scan <path>`, and `--history` modes to detect Bluesky App Password patterns (`xxxx-xxxx-xxxx-xxxx`), JWT tokens (`eyJ...`), generic API/auth tokens, private keys, absolute local paths (`/Users/...`, `/home/...`, `file:///`), and non-synthetic `did:plc:` identifiers.
  2. Enforce a strict synthetic allowlist for documentation and tests (e.g., `alice.test.invalid`, `did:plc:000000000000000000000001`), failing with exit code `1` on any violation.
  3. Register `privacy-secret-checker` in `.pre-commit-config.yaml` and cover all patterns, synthetic exemptions, and false-positive guards with unit tests.

### `SEC-2` `[P2]` — Harden credential handling, redacted logging & destructive confirmation guards
- **Goal:** Ensure Bluesky credentials are supplied ephemerally, never leaked to logs or tracebacks, and irreversible bulk deletions have multi-layered human safety guards.
- **Target Components:**
  - `src/client/auth.py`, `src/cli.py`, `src/services/deletion_service.py`, `tests/test_security.py`
- **Acceptance Criteria:**
  1. Implement `src/client/auth.py` to resolve credentials strictly from `BLUESKY_APP_PASSWORD` / `BDEL_APP_PASSWORD` environment variables or an interactive masked `getpass` prompt (never via plaintext CLI flags or `.bdel_config.json`).
  2. Redact passwords, `Authorization` headers, and access/refresh JWTs from all exceptions, debug outputs, and exported reports.
  3. Require an explicit interactive handle/count confirmation prompt whenever `bdel delete --execute` runs without `--yes`, and add a `--max-deletes N` safety cap to bound batch size.

---

## 📚 Documentation

### `DOC-1` `[P1]` — Author `AGENTS.md`, `CONTRIBUTING.md` & concise `README.md`
- **Goal:** Provide the repository's operational AI guide, contributor standards, and main landing README with clear badges, terminal previews, quick-start instructions, and concise CLI documentation.
- **Target Components:**
  - `AGENTS.md`, `CONTRIBUTING.md`, `README.md`
- **Acceptance Criteria:**
  1. Author `AGENTS.md` covering project mission, layered component boundaries, Python 3.14+ stack, Bluesky/ATProto safety invariants, and the 9 autonomous agent directives (privacy, English codebase, typing, domain exceptions, 80-column UI, tests, Ruff, Conventional Commits + CalVer, README/backlog sync).
  2. Author `CONTRIBUTING.md` documenting development setup, Ruff/Pytest checks, Conventional Commits, CalVer (`python3 -m src.version bump`), backlog rules, and the `src.security` privacy harness.
  3. Author `README.md` with shield badges (Python, CalVer `version`, Typer, Rich, httpx, Ruff, Pre-commit, MIT), an 80-column terminal output preview, concise App Password setup, Quick Start & retention recipes (`--keep-days 90`, `--before`, dry-run vs. `--execute`), CLI command reference, and links to `AGENTS.md`, `CONTRIBUTING.md`, and `BACKLOG.md` (using only synthetic handles like `alice.test.invalid`).

---

## 🧹 Simplicity

### `SIMP-1` `[P1]` — Build minimal config-first Typer CLI (`init`, `config`, `doctor`, `preview`, `delete`, `clean`)
- **Goal:** Deliver a sleek, lazy-loaded Typer CLI entry point in `src/cli.py` with zero option bloat, single-screen `--help`, and shared workspace/error orchestration.
- **Target Components:**
  - `src/cli.py`, `tests/test_cli.py`
- **Acceptance Criteria:**
  1. Implement the 6 core commands (`init`, `config`, `doctor`, `preview`, `delete`, `clean`) plus root `-V`/`--version`, `-h`/`--help`, and bare `bdel` overview, using lazy imports inside commands so startup stays fast.
  2. Extract `_WorkspaceContext`, `_resolve_workspace_context()`, and `_cli_error_boundary()` so workspace paths, language selection, and `BdelError` formatting are never duplicated across commands.
  3. Keep every command's `--help` concise and single-screen, and verify all commands, exit codes, and error paths using Typer's `CliRunner` in `tests/test_cli.py`.

### `SIMP-2` `[P3]` — Add non-interactive automation (`--json`, exit codes), E2E tests & bloat audit
- **Goal:** Make `bdel` effortless to schedule in cron or GitHub Actions while keeping the codebase free of dead code, unused i18n keys, and redundant abstractions.
- **Target Components:**
  - `src/cli.py`, `src/services/`, `src/i18n.py`, `tests/test_cli.py`, `tests/test_integration.py`
- **Acceptance Criteria:**
  1. Support `--json` machine-readable stdout on `preview` and `delete` and document deterministic exit codes (`0` success, `1` domain/runtime error, `2` auth/validation error, `3` aborted by user or safety cap).
  2. Add end-to-end tests in `tests/test_integration.py` exercising `init` -> `doctor` -> `preview` -> `delete --execute` against a mocked PDS transport and temporary workspace.
  3. Audit `src/` and `src/i18n.py` to remove any dead helpers, unused DTO fields, or orphaned localization keys, keeping `ruff`, `pytest`, `src.security`, and `src.version check` green.

---

## 🎨 Design

### `DES-1` `[P1]` — Build semantic `CUSTOM_THEME` & 80-column Rich terminal views (`ROUNDED` UI)
- **Goal:** Craft a cohesive, clutter-free 80-column Rich terminal interface with semantic theme tokens, `box.ROUNDED` framing, and scannable KPI panels.
- **Target Components:**
  - `src/presentation/console.py`, `src/presentation/views/__init__.py`, `src/presentation/views/common.py`, `src/presentation/views/doctor.py`, `src/presentation/views/preview.py`, `src/presentation/views/delete.py`, `tests/test_presentation.py`
- **Acceptance Criteria:**
  1. Define `CUSTOM_THEME` in `src/presentation/console.py` with semantic tokens (`info`, `warning`, `danger`, `success`, `metric`, `dimmed`, `panel.border`, `table.header`, `badge.*`) and use zero raw Rich color literals across `src/presentation/views/`.
  2. Render all panels and tables (`doctor`, `preview`, `delete`, `config`, `help`, `version`) strictly within 80 columns using `box.ROUNDED`, `no_wrap=True` on counts/dates/record types, live Rich progress bars during pagination/deletion, and compact 1–2 line `✔ Exported ...` footers.
  3. Verify rendering in both `en` and `es` at 80-column console width without truncation glitches or uncaught markup errors in `tests/test_presentation.py`.

### `DES-2` `[P2]` — Add period distribution bar charts in preview & optional native SVG audit charts
- **Goal:** Give users immediate visual clarity on how much content falls inside vs. outside their retention window before deleting anything, without adding heavy plotting dependencies.
- **Target Components:**
  - `src/presentation/charts.py`, `src/presentation/views/preview.py`, `src/presentation/export.py`, `tests/test_presentation.py`
- **Acceptance Criteria:**
  1. Add a monthly/yearly distribution summary table to `preview` showing kept vs. to-delete counts with inline `█`/`░` Rich share bars within 80 columns.
  2. Implement a zero-dependency native SVG chart builder in `src/presentation/charts.py` generated on demand (`--chart`) into `.output/charts/` and linked inside the `.output/` Markdown audit report.
  3. Add unit tests verifying bar proportions, zero-record edge cases, and valid SVG XML output.
