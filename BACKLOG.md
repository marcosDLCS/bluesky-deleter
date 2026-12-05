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

_All prioritized tasks completed._

---

## 🚀 Features

_No pending tasks._

---

## 🏗️ Architecture

_No pending tasks._

---

## 🔗 Cohesion

_No pending tasks._

---

## 🛡️ Security

_No pending tasks._

---

## 📚 Documentation

_No pending tasks._

---

## 🧹 Simplicity

_No pending tasks._

---

## 🎨 Design

_No pending tasks._
