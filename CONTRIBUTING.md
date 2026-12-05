# Contributing to Bluesky Deleter (`bdel`)

## 🛠️ Development Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pre-commit install
```

## ✅ Quality Standards

- **Typing & Style:** English codebase using strict Python 3.14+ typing (`X | Y`, frozen dataclasses). Format and lint with [Ruff](https://astral.sh/ruff):
  ```bash
  .venv/bin/ruff check --fix . && .venv/bin/ruff format .
  ```
- **Testing:** Run the offline test suite before committing:
  ```bash
  .venv/bin/pytest -v
  ```
- **Conventional Commits & CalVer:** Use [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`, `test:`, `chore:`) and bump the CalVer release (`YYYY.MM.NNN`) on every commit:
  ```bash
  .venv/bin/python -m src.version bump
  .venv/bin/python -m src.version check
  ```
- **Backlog:** Track open work in [`BACKLOG.md`](BACKLOG.md) (max 2 tasks per category) and remove tasks upon completion.

## 🔒 Security & Privacy Harness

Never commit real Bluesky App Passwords, JWTs, `did:plc:` IDs, or local filesystem paths. Only synthetic placeholders (`alice.test.invalid`, `did:plc:000000000000000000000001`, `xxxx-xxxx-xxxx-xxxx`) are permitted. Verify before pushing:

```bash
.venv/bin/python -m src.security          # Workspace files + full git history
.venv/bin/python -m src.security --staged # Staged changes only
```
