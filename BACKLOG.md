# 📋 Project Backlog

This document tracks prioritized, actionable tasks to harden, simplify, and maintain **Bluesky Deleter (`bdel`)**, formatted for autonomous AI agents to execute cleanly.

> [!IMPORTANT]
> **Strategic Goal & Engineering Invariants:** Now that `bdel` is feature-complete for its core deletion workflow, the primary strategic goal is keeping the codebase **concise, simple, secure, easy to understand, and maintainable**. By design, `bdel` rejects bloat: no config files, no subcommand sprawl, no report or chart exporters, and lean dependencies (`httpx`, `typer`, `rich`) — just a single focused command with a crisp Rich console UI, dry-run/preview by default, safe deletion execution, and clear end-of-run stats. All core invariants remain non-negotiable: **dry-run by default** (preview without mutating anything; explicit `--execute` and `y/N` confirmation required to delete), **pinned-post protection by default**, **zero credential/PII leakage** (App Passwords supplied via env var or masked prompt, never persisted or logged, enforced by `src/security.py` and pre-commit hooks, plus HTTPS PDS enforcement), **strict UTC timestamp handling** (with ATProto TID fallback), **AT Protocol rate-limit resilience** (`applyWrites` batching plus `429`/`Retry-After` backoff), **strict Python 3.14+ typing** (`X | Y`, frozen dataclasses), **80-column Rich UI** (`CUSTOM_THEME`, `box.ROUNDED`), **CalVer (`YYYY.MM.NNN`)**, **Ruff**, and **Pytest**.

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
5. **Core Priority Rule:** Security hardening, safety invariants (dry-run, confirmation, secret hygiene, safe markup), correctness, and simplicity/maintainability (`P1`) take strict precedence over secondary polish and convenience enhancements (`P2`/`P3`).
6. **Zero Completed History:** When a task is completed, it must be **removed** from both the summary table and its category section in `BACKLOG.md`.

---

## 📊 Prioritized Task Overview

| ID | Priority | Category | Title | Target Components |
| :--- | :---: | :--- | :--- | :--- |
| `SEC-1` | `P1` | Security | Harden PDS URL validation and full credential/JWT redaction | `src/client/atproto.py`, `src/cli.py`, `tests/test_client.py`, `tests/test_cli.py` |
| `DES-1` | `P1` | Design | Escape dynamic Rich markup and fix zero-target `--execute` stats state | `src/presentation/views.py`, `src/cli.py`, `tests/test_presentation.py`, `tests/test_cli.py` |
| `ARCH-1` | `P1` | Architecture | Harden XRPC JSON parsing, token-refresh retries & explicit protection flag | `src/client/atproto.py`, `src/domain/models.py`, `src/criteria/engine.py`, `tests/test_client.py`, `tests/test_domain.py` |
| `FEAT-1` | `P1` | Features | Add fail-fast cutoff validation, `Ctrl+C` handling & script-safe exit codes | `src/cli.py`, `src/runner.py`, `tests/test_cli.py`, `tests/test_runner.py` |
| `COH-1` | `P1` | Cohesion | Unify duplicated UTC parsing, collection NSIDs, regex checks & constants | `src/domain/models.py`, `src/criteria/engine.py`, `src/client/atproto.py`, `src/runner.py`, `src/cli.py` |
| `SIMP-1` | `P1` | Simplicity | Unify CLI/runner orchestration and remove redundant `requirements.txt` | `src/cli.py`, `src/runner.py`, `requirements.txt`, `tests/test_cli.py`, `tests/test_runner.py` |
| `SEC-2` | `P2` | Security | Mask matched secrets in scanner output and tighten hook/dependency hygiene | `src/security.py`, `pyproject.toml`, `.pre-commit-config.yaml`, `tests/test_security.py` |
| `ARCH-2` | `P2` | Architecture | Eliminate `runpy` import warning and enforce `README.md` CalVer checks | `src/__init__.py`, `src/version.py`, `tests/test_version.py` |
| `FEAT-2` | `P2` | Features | Expose `--samples` preview control and extend pinned protection to replies | `src/cli.py`, `src/runner.py`, `tests/test_cli.py`, `tests/test_runner.py` |
| `COH-2` | `P2` | Cohesion | Consolidate shared test fixtures and mock XRPC transport in `tests/conftest.py` | `tests/conftest.py`, `tests/test_*.py` |
| `SIMP-2` | `P2` | Simplicity | Simplify `src/security.py` with declarative rules, shared diff parser & `argparse` | `src/security.py`, `tests/test_security.py` |
| `DES-2` | `P2` | Design | Polish 80-column criteria summary, narrow tables & error overflow counts | `src/presentation/views.py`, `tests/test_presentation.py` |
| `DOC-1` | `P2` | Documentation | Group CLI `--help` options with `rich_help_panel` and crisp 80-col copy | `src/cli.py`, `tests/test_cli.py` |
| `DOC-2` | `P3` | Documentation | Sync `README.md`, `AGENTS.md`, and `CONTRIBUTING.md` with current codebase | `README.md`, `AGENTS.md`, `CONTRIBUTING.md` |

---

## 🚀 Features

### `FEAT-1` `[P1]` — Add fail-fast cutoff validation, `Ctrl+C` handling & script-safe exit codes
- **Goal:** Catch contradicting retention rules before prompting/authenticating, handle user interruption cleanly without raw tracebacks, and return predictable POSIX exit codes for interactive and automated runs.
- **Target Components:**
  - `src/cli.py`, `src/runner.py`, `tests/test_cli.py`, `tests/test_runner.py`
- **Acceptance Criteria:**
  1. Validate `resolve_cutoff(criteria, evaluated_at)` in `src/cli.py` immediately after parsing options (before `_resolve_credentials` and network calls) so contradicting `--keep-days` + `--after` rules fail fast without auth or record pagination.
  2. Catch `KeyboardInterrupt` cleanly in `src/cli.py`, printing a concise semantic warning (without a Python traceback) and exiting with standard code `130`.
  3. Return exit code `1` when `--execute` completes with `stats.failed > 0` (preserving `0` for clean dry-runs, declined confirmation aborts, and zero-failure executions), verified with `CliRunner` tests.

### `FEAT-2` `[P2]` — Expose `--samples` preview control and extend pinned protection to replies
- **Goal:** Wire the existing `max_samples` preview parameter to a concise CLI option so users can inspect more (or zero) sample targets before confirming deletion, and ensure pinned records are protected even when targeting only replies.
- **Target Components:**
  - `src/cli.py`, `src/runner.py`, `tests/test_cli.py`, `tests/test_runner.py`
- **Acceptance Criteria:**
  1. Add `--samples` (`int`, `min=0`, default `5`) in `src/cli.py` passed directly to `render_preview(..., max_samples=samples)` so users can inspect additional candidates or pass `--samples 0` for a summary-only preview.
  2. Update `plan_deletion` in `src/runner.py` to query `get_pinned_post_uri()` whenever `criteria.keep_pinned` is `True` and either `RecordType.POST` or `RecordType.REPLY` is targeted (both reside in `app.bsky.feed.post`).
  3. Add unit tests covering `--samples 0`, custom `--samples`, and pinned-reply protection.

---

## 🏗️ Architecture

### `ARCH-1` `[P1]` — Harden XRPC JSON parsing, token-refresh retries & explicit protection flag
- **Goal:** Eliminate subtle runtime edge cases in `AtProtoClient` and remove brittle string matching in `DeletionPlan.protected_count`.
- **Target Components:**
  - `src/client/atproto.py`, `src/domain/models.py`, `src/criteria/engine.py`, `tests/test_client.py`, `tests/test_domain.py`
- **Acceptance Criteria:**
  1. Guard all `response.json()` calls in `AtProtoClient` (`login`, `refresh_session`, `get_pinned_post_uri`, `get_post_like_counts`, `list_records`) so malformed/non-JSON upstream responses raise typed `AuthError` or `ApiError` instead of raw `ValueError`/`JSONDecodeError`.
  2. Ensure the one-time `refresh_session()` retry in `AtProtoClient._request` does not consume a `max_retries` attempt (so expired tokens still recover when `max_retries=0`), and leave `like_count` as `None` (instead of coercing to `0`) when a URI is omitted from `app.bsky.feed.getPosts`.
  3. Add an explicit `protected: bool = False` field to `RecordDecision` (set in `evaluate_record` for pinned posts) and compute `DeletionPlan.protected_count` from `decision.protected` instead of matching `"pinned" in decision.reason.lower()`, with unit tests covering all three fixes.

### `ARCH-2` `[P2]` — Eliminate `runpy` import warning and enforce `README.md` CalVer checks
- **Goal:** Keep `python -m src.version` warning-free and ensure CalVer validation and pre-commit auto-staging stay consistent across `src/version.py`, `pyproject.toml`, and `README.md`.
- **Target Components:**
  - `src/__init__.py`, `src/version.py`, `tests/test_version.py`
- **Acceptance Criteria:**
  1. Remove the eager `from src.version import __version__` import in `src/__init__.py` (or expose `__version__` lazily via PEP 562 `__getattr__`) so `python -m src.version check` emits zero `RuntimeWarning`.
  2. Extend `check_version_consistency()` in `src/version.py` to also verify the `README.md` version badge when present, and update `check_commit_version_bump()` to stage `README.md` alongside `src/version.py` and `pyproject.toml`.
  3. Add unit tests verifying `README.md` badge mismatch detection and warning-free `src.version` module invocation.

---

## 🔗 Cohesion

### `COH-1` `[P1]` — Unify duplicated UTC parsing, collection NSIDs, regex checks & constants
- **Goal:** Establish a single source of truth for shared constants, UTC datetime helpers, regex validation, and AT Protocol collection mappings across layers.
- **Target Components:**
  - `src/domain/models.py`, `src/criteria/engine.py`, `src/client/atproto.py`, `src/runner.py`, `src/cli.py`
- **Acceptance Criteria:**
  1. Define a single canonical `DEFAULT_PDS_URL` constant (reused by `models.py`, `atproto.py`, and `cli.py`) and derive collection lists and record-type dispatch in `AtProtoClient` (`fetch_records`, `_parse_record_item`) from `RecordType.collection` instead of repeating literal NSID strings.
  2. Consolidate duplicate ISO-8601 UTC parsing (`parse_utc_date` vs. `parse_record_timestamp`) and timezone-awareness checks (`_require_aware_datetime`, `_require_utc`, and the inline check in `src/runner.py`) into one shared utility.
  3. Eliminate redundant regex compilation between `DeletionCriteria.__post_init__` and `src/criteria/engine.py` while keeping all existing unit tests green.

### `COH-2` `[P2]` — Consolidate shared test fixtures and mock XRPC transport in `tests/conftest.py`
- **Goal:** Remove repeated synthetic identifiers, TID encoders, record builders, and `httpx.MockTransport` boilerplate copy-pasted across test files so the test suite stays concise and maintainable.
- **Target Components:**
  - `tests/conftest.py`, `tests/test_cli.py`, `tests/test_client.py`, `tests/test_criteria.py`, `tests/test_domain.py`, `tests/test_presentation.py`, `tests/test_runner.py`
- **Acceptance Criteria:**
  1. Create `tests/conftest.py` providing shared synthetic constants (`SYNTHETIC_DID`, `SYNTHETIC_HANDLE`, `SYNTHETIC_PW`), a `make_record()` factory, `encode_tid()`, and a configurable mock XRPC transport/client builder.
  2. Refactor existing test modules to use these shared helpers and replace the unused-import workaround `test_naive_timezone_in_test_helper_unused_import_guard` in `tests/test_client.py` by folding its assertion into `test_timestamp_and_uri_helpers`.
  3. Confirm full test suite parity (zero lost behavioral assertions) with reduced test boilerplate.

---

## 🛡️ Security

### `SEC-1` `[P1]` — Harden PDS URL validation and full credential/JWT redaction
- **Goal:** Prevent cleartext credential transmission over non-HTTPS PDS URLs and ensure all sensitive tokens (App Password, session JWTs, Bearer values) are scrubbed from every CLI error path.
- **Target Components:**
  - `src/client/atproto.py`, `src/cli.py`, `tests/test_client.py`, `tests/test_cli.py`
- **Acceptance Criteria:**
  1. Validate `pds_url` in `AtProtoClient.__init__` (and fail fast in `src/cli.py` before prompting for credentials): require `https://` with a valid host, reject embedded URL userinfo (`user:pass@`), and raise `ValidationError` on invalid URLs.
  2. Expand CLI error redaction in `src/cli.py` beyond `app_password` to scrub active session JWTs (`access_jwt`, `refresh_jwt`) and `Bearer ...` / JWT patterns from both `BdelError` and unexpected exception output.
  3. Add unit tests verifying non-HTTPS/malformed PDS URLs raise `ValidationError` before auth and that leaked JWTs/passwords never appear in rendered output.

### `SEC-2` `[P2]` — Mask matched secrets in scanner output and tighten hook/dependency hygiene
- **Goal:** Prevent `src/security.py` from echoing raw leaked secrets into terminal or CI logs, stop double-reporting `file:///` paths, and align pre-commit and dependency bounds.
- **Target Components:**
  - `src/security.py`, `pyproject.toml`, `.pre-commit-config.yaml`, `tests/test_security.py`
- **Acceptance Criteria:**
  1. Mask matched secret substrings inside `Finding.preview` in `src/security.py` (e.g., replacing matches with `[REDACTED]`) so violation reports show file, line, and category without printing raw credentials, and avoid emitting duplicate `local_path` findings on `file:///` URIs.
  2. Align `.pre-commit-config.yaml` (`ruff-pre-commit` version aligned with installed Ruff `0.17.x`, and `privacy-secret-checker` using `--staged` for fast commits while full-history remains available via `python -m src.security`) and review minimum dependency bounds in `pyproject.toml`.
  3. Add unit tests verifying masked previews never contain raw secret strings and `file:///` paths produce a single finding.

---

## 📚 Documentation

### `DOC-1` `[P2]` — Group CLI `--help` options with `rich_help_panel` and crisp 80-col copy
- **Goal:** Make `bdel --help` easy to scan at a glance by grouping related options into clear panels and tightening option help strings for 80-column terminals.
- **Target Components:**
  - `src/cli.py`, `tests/test_cli.py`
- **Acceptance Criteria:**
  1. Assign Typer `rich_help_panel` groups in `src/cli.py`: `Authentication` (`--handle`, `--pds`), `Retention & Filters` (`--keep-days`, `--before`, `--after`, `--types`, `--keep-pinned`, `--match-text`, `--exclude-text`, `--max-likes`, `--max-deletes`), and `Execution` (`--execute`, `--yes`, `--samples`, `--version`).
  2. Tighten help strings so options avoid awkward mid-word ellipsis at 80 columns and add a brief epilog showing dry-run and execute examples.
  3. Add a `CliRunner` test in `tests/test_cli.py` verifying grouped help sections and key options render cleanly.

### `DOC-2` `[P3]` — Sync `README.md`, `AGENTS.md`, and `CONTRIBUTING.md` with current codebase
- **Goal:** Keep project documentation concise, accurate, and fully aligned with current CLI options, exit codes, module responsibilities, and tooling commands.
- **Target Components:**
  - `README.md`, `AGENTS.md`, `CONTRIBUTING.md`
- **Acceptance Criteria:**
  1. Update `README.md` Terminal Preview (showing non-truncated `types=all` criteria and sample target rows), document exit codes (`0`, `1`, `130`), HTTPS PDS requirement, `@handle`/`did:` input, and keep the CLI options table synced with `src/cli.py`.
  2. Update `AGENTS.md` module layout to reflect optional criteria filters, lazy like-count hydration, and single-source `pyproject.toml` packaging, and standardize `.venv/bin/python` invocations across `AGENTS.md` and `CONTRIBUTING.md`.
  3. Confirm all documentation passes `.venv/bin/python -m src.security --files-only` using only synthetic identifiers (`alice.test.invalid`, `did:plc:000000000000000000000001`).

---

## 🧹 Simplicity

### `SIMP-1` `[P1]` — Unify CLI/runner orchestration and remove redundant `requirements.txt`
- **Goal:** Eliminate divergent orchestration logic between `src/cli.py` and `src/runner.py` and maintain `pyproject.toml` as the single source of truth for dependencies.
- **Target Components:**
  - `src/cli.py`, `src/runner.py`, `requirements.txt`, `tests/test_cli.py`, `tests/test_runner.py`
- **Acceptance Criteria:**
  1. Consolidate `src/cli.py` and `src/runner.py` onto one orchestration path (wiring `src/cli.py` through `run_deletion_workflow` with an `on_plan` / `confirm_fn` hook or removing unused wrapper duplication and redundant locals such as `should_execute`), so CLI and runner tests exercise the same flow.
  2. Delete redundant `requirements.txt` (relying on `pyproject.toml` and `pip install -e ".[dev]"`) and ensure no scripts or docs reference `requirements.txt`.
  3. Verify all CLI and runner tests pass with fewer lines and zero behavior regressions.

### `SIMP-2` `[P2]` — Simplify `src/security.py` with declarative rules, shared diff parser & `argparse`
- **Goal:** Cut the size and complexity of `src/security.py` (~496 lines) while keeping all scanning rules, exemptions, and CLI modes intact.
- **Target Components:**
  - `src/security.py`, `tests/test_security.py`
- **Acceptance Criteria:**
  1. Replace the manual `while idx < len(args)` CLI argument loop with stdlib `argparse`, preserving `--files-only`, `--staged`, `--history`, `--scan <path>`, and `-h`/`--help`.
  2. Unify duplicated unified-diff hunk parsing between `scan_staged_diff` and `scan_git_history` into one shared helper, and drive `scan_text` from a concise declarative rule table instead of repetitive per-pattern loops.
  3. Verify all `tests/test_security.py` tests pass with noticeably lower line count and improved readability.

---

## 🎨 Design

### `DES-1` `[P1]` — Escape dynamic Rich markup and fix zero-target `--execute` stats state
- **Goal:** Prevent Rich `MarkupError` crashes or unintended styling from regex filters/API error text, normalize actor display, and display an accurate status when `--execute` finds zero targets.
- **Target Components:**
  - `src/presentation/views.py`, `src/cli.py`, `tests/test_presentation.py`, `tests/test_cli.py`
- **Acceptance Criteria:**
  1. Replace `Text.from_markup` interpolation of dynamic/untrusted strings (`handle`, `criteria_line`, `stats.errors`, and CLI error messages) with `Text.assemble` or `rich.markup.escape`, verifying regexes containing `[a-z]+` or `[/dimmed]` and bracketed API errors render safely.
  2. Normalize actor formatting in `views.py` so handles with a leading `@` never render as `@@handle` and `did:` identifiers render without a bogus `@` prefix.
  3. Fix the zero-target `--execute` flow so `render_stats` renders an accurate execution/no-op state instead of printing `DRY-RUN COMPLETE`, verified with unit tests.

### `DES-2` `[P2]` — Polish 80-column criteria summary, narrow tables & error overflow counts
- **Goal:** Keep console output clean and legible at 80 columns and narrower terminal widths without truncating default criteria summaries or silently hiding error counts.
- **Target Components:**
  - `src/presentation/views.py`, `tests/test_presentation.py`
- **Acceptance Criteria:**
  1. Display `types=all` in `_format_criteria_summary` when all four `RecordType` values are selected so default criteria summaries (`keep-days=90 · cutoff=... · types=all · pinned=keep`) fit completely within 80 columns without ellipsis.
  2. Make `sample_table` column widths adapt gracefully on terminals narrower than 80 columns (e.g., 60 columns) while preserving `no_wrap=True` on `Date`/`Type` and strict `<= 80` column bounds.
  3. Display `... and N more error(s)` in `render_stats` when `len(stats.errors) > 5`, verified with unit tests in `tests/test_presentation.py`.
