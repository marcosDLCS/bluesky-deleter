"""Security and privacy scanner for Bluesky Deleter (bdel).

Prevents accidental commits of Bluesky App Passwords, session JWTs, real
did:plc identifiers, private tokens, or local filesystem paths across
workspace files, staged git diffs, and commit history.
"""

from __future__ import annotations

import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

# Bluesky App Passwords are 4 groups of 4 lowercase alphanumeric characters (xxxx-xxxx-xxxx-xxxx).
APP_PASSWORD_PATTERN: re.Pattern[str] = re.compile(
    r"(?<![A-Za-z0-9-])([a-z0-9]{4}-[a-z0-9]{4}-[a-z0-9]{4}-[a-z0-9]{4})(?![A-Za-z0-9-])"
)

# Synthetic App Password placeholders permitted in docs and tests.
SYNTHETIC_APP_PASSWORDS: frozenset[str] = frozenset(
    {
        "xxxx-xxxx-xxxx-xxxx",
        "0000-0000-0000-0000",
        "aaaa-bbbb-cccc-dddd",
        "abcd-efgh-ijkl-mnop",
    }
)
SYNTHETIC_PREFIXES: tuple[str, ...] = (
    "test-",
    "fake-",
    "mock-",
    "demo-",
    "example-",
    "xxxx-",
    "placeholder",
)

# 3-segment JWT tokens (e.g. AT Protocol accessJwt / refreshJwt).
JWT_PATTERN: re.Pattern[str] = re.compile(
    r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"
)

# Standard AT Protocol did:plc identifier (24 base32 chars).
DID_PLC_PATTERN: re.Pattern[str] = re.compile(r"\bdid:plc:[a-z0-9]{24}\b", re.IGNORECASE)
SYNTHETIC_DID_PATTERN: re.Pattern[str] = re.compile(r"^did:plc:0{16,}[0-9]{1,8}$", re.IGNORECASE)

# Approved synthetic handle domains for docs and tests.
SYNTHETIC_HANDLE_SUFFIXES: tuple[str, ...] = (
    ".test.invalid",
    ".example.invalid",
    ".example.com",
    ".example",
)

# Generic secrets, private keys, and provider tokens.
PEM_KEY_PATTERN: re.Pattern[str] = re.compile(
    r"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----"
)
BEARER_PATTERN: re.Pattern[str] = re.compile(r"(?i)\bbearer\s+[a-z0-9_\-.]{20,}\b")
ASSIGNED_SECRET_PATTERN: re.Pattern[str] = re.compile(
    r"(?i)\b(?:bluesky_app_password|bdel_app_password|api[_-]?key|secret[_-]?token|"
    r"auth[_-]?token|access[_-]?token)\s*[:=]\s*['\"]([a-zA-Z0-9_\-/.+=]{8,})['\"]"
)
AWS_KEY_PATTERN: re.Pattern[str] = re.compile(r"\bAKIA[0-9A-Z]{16}\b")
GITHUB_TOKEN_PATTERN: re.Pattern[str] = re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{36,}\b")
SLACK_TOKEN_PATTERN: re.Pattern[str] = re.compile(r"\bxox[baprs]-[0-9a-zA-Z-]{10,48}\b")

# Absolute local filesystem paths (macOS / Linux / file URIs).
LOCAL_USER_PATH_PATTERN: re.Pattern[str] = re.compile(
    r"/(?:Users|home)/([a-zA-Z0-9._-]+)/\S*", re.IGNORECASE
)
FILE_URI_PATTERN: re.Pattern[str] = re.compile(r"file:///([a-zA-Z0-9._/-]+)", re.IGNORECASE)
PLACEHOLDER_USERNAMES: frozenset[str] = frozenset({"...", "user", "username", "yourname"})

IGNORED_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        ".pytest_cache",
        ".ruff_cache",
        "__pycache__",
        "build",
        "dist",
        "bluesky_deleter.egg-info",
    }
)

IGNORED_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".dylib",
        ".gif",
        ".gz",
        ".ico",
        ".jpeg",
        ".jpg",
        ".pdf",
        ".png",
        ".pyc",
        ".pyo",
        ".so",
        ".svg",
        ".tar",
        ".whl",
        ".zip",
    }
)


@dataclass(frozen=True)
class Finding:
    """Represents a single privacy or secret leak detected during scanning."""

    line: int
    category: str
    match: str
    preview: str


def is_synthetic_app_password(token: str) -> bool:
    """Return True if token is an approved synthetic App Password placeholder."""
    lowered = token.lower()
    return lowered in SYNTHETIC_APP_PASSWORDS or lowered.startswith(SYNTHETIC_PREFIXES)


def is_synthetic_did(did: str) -> bool:
    """Return True if a did:plc identifier matches the zero-padded synthetic format."""
    return bool(SYNTHETIC_DID_PATTERN.fullmatch(did.strip()))


def is_synthetic_handle(handle: str) -> bool:
    """Return True if a Bluesky handle uses a reserved synthetic domain."""
    lowered = handle.strip().lower()
    return any(lowered.endswith(suffix) for suffix in SYNTHETIC_HANDLE_SUFFIXES)


def _is_synthetic_secret_value(value: str) -> bool:
    """Return True if an assigned secret value is an approved synthetic placeholder."""
    lowered = value.lower()
    return is_synthetic_app_password(lowered) or lowered.startswith(SYNTHETIC_PREFIXES)


def _mask_preview(line_text: str, max_len: int = 80) -> str:
    """Trim line text for readable violation summaries."""
    stripped = line_text.strip()
    if len(stripped) <= max_len:
        return stripped
    return stripped[: max_len - 3] + "..."


def scan_text(text: str, *, line_offset: int = 1) -> list[Finding]:
    """Scan multi-line text for secrets, real DIDs, and local filesystem paths."""
    findings: list[Finding] = []
    for idx, line in enumerate(text.splitlines(), start=line_offset):
        preview = _mask_preview(line)

        for match in APP_PASSWORD_PATTERN.finditer(line):
            token = match.group(1)
            if not is_synthetic_app_password(token):
                findings.append(
                    Finding(line=idx, category="app_password", match=token, preview=preview)
                )

        for match in JWT_PATTERN.finditer(line):
            findings.append(
                Finding(line=idx, category="jwt_token", match=match.group(0), preview=preview)
            )

        for match in DID_PLC_PATTERN.finditer(line):
            did = match.group(0)
            if not is_synthetic_did(did):
                findings.append(Finding(line=idx, category="did_plc", match=did, preview=preview))

        if pem_match := PEM_KEY_PATTERN.search(line):
            findings.append(
                Finding(
                    line=idx,
                    category="private_key",
                    match=pem_match.group(0),
                    preview=preview,
                )
            )

        for match in BEARER_PATTERN.finditer(line):
            findings.append(
                Finding(line=idx, category="bearer_token", match=match.group(0), preview=preview)
            )

        for match in ASSIGNED_SECRET_PATTERN.finditer(line):
            secret_val = match.group(1)
            if not _is_synthetic_secret_value(secret_val):
                findings.append(
                    Finding(
                        line=idx,
                        category="assigned_secret",
                        match=match.group(0),
                        preview=preview,
                    )
                )

        for category, pattern in (
            ("aws_key", AWS_KEY_PATTERN),
            ("github_token", GITHUB_TOKEN_PATTERN),
            ("slack_token", SLACK_TOKEN_PATTERN),
        ):
            for match in pattern.finditer(line):
                findings.append(
                    Finding(line=idx, category=category, match=match.group(0), preview=preview)
                )

        for match in LOCAL_USER_PATH_PATTERN.finditer(line):
            username = match.group(1).lower()
            if username not in PLACEHOLDER_USERNAMES:
                findings.append(
                    Finding(
                        line=idx,
                        category="local_path",
                        match=match.group(0),
                        preview=preview,
                    )
                )

        for match in FILE_URI_PATTERN.finditer(line):
            target = match.group(1).strip(".")
            if target:
                findings.append(
                    Finding(
                        line=idx,
                        category="local_path",
                        match=match.group(0),
                        preview=preview,
                    )
                )

    return findings


def _should_skip_file(file_path: Path, root: Path) -> bool:
    """Return True if a path belongs to an ignored directory or binary extension."""
    try:
        rel_parts = file_path.relative_to(root).parts
    except ValueError:
        rel_parts = file_path.parts

    if any(part in IGNORED_DIRS for part in rel_parts):
        return True
    return file_path.suffix.lower() in IGNORED_EXTENSIONS


def scan_file(file_path: Path) -> list[Finding]:
    """Scan a single text file, returning an empty list for binary or unreadable files."""
    if not file_path.is_file() or file_path.suffix.lower() in IGNORED_EXTENSIONS:
        return []

    raw = file_path.read_bytes()
    if b"\x00" in raw:
        return []

    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return []

    return scan_text(text)


def scan_directory(root: Path) -> dict[Path, list[Finding]]:
    """Recursively scan a directory tree and return findings grouped by file path."""
    results: dict[Path, list[Finding]] = {}
    if root.is_file():
        findings = scan_file(root)
        if findings:
            results[root] = findings
        return results

    for path in sorted(root.rglob("*")):
        if not path.is_file() or _should_skip_file(path, root):
            continue
        findings = scan_file(path)
        if findings:
            results[path] = findings
    return results


def _parse_diff_findings(diff_output: str) -> dict[str, list[Finding]]:
    """Parse added lines from a unified git diff and scan them for violations."""
    findings_by_file: dict[str, list[Finding]] = {}
    current_file = "<unknown>"
    current_line = 0
    hunk_pattern = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")

    for raw_line in diff_output.splitlines():
        if raw_line.startswith("+++ b/"):
            current_file = raw_line[6:]
            continue
        if raw_line.startswith("+++ "):
            continue
        if hunk_match := hunk_pattern.match(raw_line):
            current_line = int(hunk_match.group(1))
            continue
        if raw_line.startswith("+"):
            line_findings = scan_text(raw_line[1:], line_offset=current_line)
            if line_findings:
                findings_by_file.setdefault(current_file, []).extend(line_findings)
            current_line += 1
        elif not raw_line.startswith("-"):
            current_line += 1

    return findings_by_file


def scan_staged_diff(repo_root: Path) -> dict[str, list[Finding]]:
    """Scan staged git additions for prohibited secrets or local paths."""
    res = subprocess.run(
        ["git", "diff", "--cached", "-U0", "--no-color"],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0 or not res.stdout:
        return {}
    return _parse_diff_findings(res.stdout)


def scan_git_history(repo_root: Path) -> list[tuple[str, str, Finding]]:
    """Scan all added lines across git commit history in a single pass."""
    res = subprocess.run(
        ["git", "log", "--all", "-p", "--no-color"],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
    )
    if res.returncode != 0 or not res.stdout:
        return []

    history_findings: list[tuple[str, str, Finding]] = []
    current_commit = "unknown"
    current_file = "<unknown>"
    current_line = 0
    hunk_pattern = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")

    for raw_line in res.stdout.splitlines():
        if raw_line.startswith("commit "):
            current_commit = raw_line.split()[1][:12]
            continue
        if raw_line.startswith("+++ b/"):
            current_file = raw_line[6:]
            continue
        if raw_line.startswith("+++ "):
            continue
        if hunk_match := hunk_pattern.match(raw_line):
            current_line = int(hunk_match.group(1))
            continue
        if raw_line.startswith("+"):
            for finding in scan_text(raw_line[1:], line_offset=current_line):
                history_findings.append((current_commit, current_file, finding))
            current_line += 1
        elif not raw_line.startswith("-"):
            current_line += 1

    return history_findings


def _find_repo_root(start_path: Path | None = None) -> Path:
    """Locate repository root containing pyproject.toml or .git."""
    current = (start_path or Path.cwd()).resolve()
    for directory in [current, *current.parents]:
        if (directory / "pyproject.toml").is_file() or (directory / ".git").exists():
            return directory
    return current


def check_privacy(
    repo_root: Path | None = None,
    *,
    include_history: bool = True,
    staged_only: bool = False,
    scan_path: str | None = None,
) -> int:
    """Run privacy and secret checks and return 0 if clean or 1 on violations."""
    root = _find_repo_root(repo_root)

    if scan_path is not None:
        target = Path(scan_path)
        if not target.is_absolute():
            target = root / target
        if not target.exists():
            print(f"Error: Scan target '{scan_path}' does not exist.", file=sys.stderr)
            return 1
        findings_map = scan_directory(target)
        if findings_map:
            print("\n[SECURITY ERROR] Violations detected:")
            for path, items in findings_map.items():
                print(f"File: {path}")
                for item in items:
                    print(f"  Line {item.line} [{item.category}]: {item.preview}")
            return 1
        print(f"Security scan passed: '{scan_path}' is clean.")
        return 0

    if staged_only:
        staged_findings = scan_staged_diff(root)
        if staged_findings:
            print("\n[SECURITY ERROR] Violations detected in staged changes:")
            for rel_path, items in staged_findings.items():
                print(f"File: {rel_path}")
                for item in items:
                    print(f"  Line ~{item.line} [{item.category}]: {item.preview}")
            return 1
        print("Staged changes are clean of secrets and private identifiers.")
        return 0

    has_violations = False
    file_findings = scan_directory(root)
    if file_findings:
        has_violations = True
        print("\n[SECURITY ERROR] Violations detected in repository files:")
        for file_path, items in file_findings.items():
            rel_path = file_path.relative_to(root)
            print(f"File: {rel_path}")
            for item in items:
                print(f"  Line {item.line} [{item.category}]: {item.preview}")

    if include_history:
        history_findings = scan_git_history(root)
        if history_findings:
            has_violations = True
            print("\n[SECURITY ERROR] Violations detected in git history:")
            for commit_hash, loc, item in history_findings:
                print(
                    f"  Commit {commit_hash} ({loc}:{item.line}) [{item.category}]: {item.preview}"
                )

    if has_violations:
        print("\nRemove or anonymize all detected violations before committing.\n")
        return 1

    print("Privacy & Security Check passed: repository files and git history are clean.")
    return 0


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for repository security audits and pre-commit hooks."""
    args = list(sys.argv[1:] if argv is None else argv)

    if any(arg in ("-h", "--help") for arg in args):
        print(
            "Bluesky Deleter (bdel) — Privacy & Secret Scanner\n\n"
            "Usage:\n"
            "  python -m src.security                 Audit workspace files and git history\n"
            "  python -m src.security --files-only    Audit workspace files only\n"
            "  python -m src.security --staged        Audit git staged changes (pre-commit)\n"
            "  python -m src.security --history       Audit workspace files and git history\n"
            "  python -m src.security --scan <path>   Audit a specific file or directory\n"
        )
        return 0

    scan_path: str | None = None
    idx = 0
    while idx < len(args):
        arg = args[idx]
        if arg == "--scan":
            if idx + 1 >= len(args) or args[idx + 1].startswith("-"):
                print("Error: '--scan' requires a file or directory path.", file=sys.stderr)
                return 1
            scan_path = args[idx + 1]
            idx += 2
            continue
        if arg.startswith("--scan="):
            scan_path = arg.split("=", 1)[1]
            if not scan_path:
                print("Error: '--scan' requires a non-empty path.", file=sys.stderr)
                return 1
        elif arg not in ("--files-only", "--staged", "--history"):
            print(f"Error: Unknown option '{arg}'.", file=sys.stderr)
            return 1
        idx += 1

    if scan_path is not None:
        return check_privacy(scan_path=scan_path)

    is_staged_only = "--staged" in args
    is_files_only = "--files-only" in args
    return check_privacy(
        include_history=not is_files_only and not is_staged_only,
        staged_only=is_staged_only,
    )


if __name__ == "__main__":
    sys.exit(main())
