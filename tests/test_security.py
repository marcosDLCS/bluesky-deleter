"""Tests for the privacy and secret scanner in src.security."""

from __future__ import annotations

from pathlib import Path

from src.security import (
    _parse_diff_findings,
    check_privacy,
    is_synthetic_app_password,
    is_synthetic_did,
    is_synthetic_handle,
    main,
    scan_directory,
    scan_file,
    scan_text,
)


def test_detects_real_app_password_and_exempts_synthetic() -> None:
    real_pw = "ab12" + "-" + "cd34" + "-" + "ef56" + "-" + "gh78"
    findings = scan_text(f'password = "{real_pw}"')
    assert len(findings) == 1
    assert findings[0].category == "app_password"
    assert findings[0].match == real_pw

    # Synthetic placeholders and UUIDs must not trigger
    assert is_synthetic_app_password("xxxx-xxxx-xxxx-xxxx")
    assert is_synthetic_app_password("test-1234-5678-abcd")
    clean = scan_text(
        'placeholder = "xxxx-xxxx-xxxx-xxxx"\n'
        'uuid = "550e8400-e29b-41d4-a716-446655440000"\n'
        'demo = "aaaa-bbbb-cccc-dddd"\n'
    )
    assert clean == []


def test_detects_jwt_tokens_and_ignores_short_placeholders() -> None:
    jwt = (
        "eyJ"
        + "hbGciOiJIUzI1NiJ9."
        + "eyJ"
        + "zdWIiOiIxMjM0NTY3ODkwIn0."
        + "SflKxwRJSMeKKF2QT4fwpMeJf36POk6y"
    )
    findings = scan_text(f"token: {jwt}")
    assert len(findings) == 1
    assert findings[0].category == "jwt_token"

    assert scan_text("Detect JWT tokens (`eyJ...`) in code.") == []


def test_detects_non_synthetic_did_plc_and_exempts_synthetic() -> None:
    real_did = "did:plc:" + "a1b2c3d4" * 3
    findings = scan_text(f"actor = '{real_did}'")
    assert len(findings) == 1
    assert findings[0].category == "did_plc"
    assert findings[0].match == real_did

    synthetic_did = "did:plc:000000000000000000000001"
    assert is_synthetic_did(synthetic_did)
    assert not is_synthetic_did(real_did)
    assert scan_text(f"actor = '{synthetic_did}'") == []


def test_synthetic_handle_helper() -> None:
    assert is_synthetic_handle("alice.test.invalid")
    assert is_synthetic_handle("bob.example.invalid")
    assert not is_synthetic_handle("alice.bsky.social")


def test_detects_keys_tokens_and_provider_secrets() -> None:
    pem = "-----BEGIN " + "RSA PRIVATE KEY-----"
    bearer = "Bearer " + "abcDEF1234567890_xyz987"
    assigned = "api_key = '" + "superSecretValue12345" + "'"
    aws = "AKIA" + "IOSFODNN7EXAMPLE"
    gh = "ghp_" + "A" * 36
    slack = "xoxb-" + "123456789012-123456789012"

    payload = "\n".join([pem, bearer, assigned, aws, gh, slack])
    categories = {f.category for f in scan_text(payload)}
    assert categories == {
        "private_key",
        "bearer_token",
        "assigned_secret",
        "aws_key",
        "github_token",
        "slack_token",
    }

    # Synthetic assigned secret value is exempted
    assert scan_text('api_key = "test-placeholder-token"') == []


def test_detects_local_paths_and_exempts_doc_placeholders() -> None:
    mac_path = "/" + "Users/realperson/workspace/secret.txt"
    linux_path = "/" + "home/realperson/.ssh/id_rsa"
    file_uri = "file://" + "/Users" + "/realperson/project"

    findings = scan_text(f"{mac_path}\n{linux_path}\n{file_uri}")
    assert len(findings) == 4  # mac_path + linux_path + file_uri matches both file:// and /Users/
    assert all(f.category == "local_path" for f in findings)

    # Generic documentation placeholders must not trigger
    assert scan_text("Paths like `/Users/...`, `/home/...`, or `file:///`") == []


def test_scan_file_and_directory_skips_ignored_and_binary(tmp_path: Path) -> None:
    venv_dir = tmp_path / ".venv"
    venv_dir.mkdir()
    real_did = "did:plc:" + "z9y8x7w6" * 3
    (venv_dir / "ignored.py").write_text(real_did, encoding="utf-8")

    binary_file = tmp_path / "data.bin"
    binary_file.write_bytes(b"\x00\x01\x02" + real_did.encode("utf-8"))
    assert scan_file(binary_file) == []

    clean_file = tmp_path / "clean.py"
    clean_file.write_text('HANDLE = "alice.test.invalid"\n', encoding="utf-8")
    assert scan_directory(tmp_path) == {}

    dirty_file = tmp_path / "leak.py"
    dirty_file.write_text(f'DID = "{real_did}"\n', encoding="utf-8")
    dir_findings = scan_directory(tmp_path)
    assert list(dir_findings.keys()) == [dirty_file]
    assert dir_findings[dirty_file][0].category == "did_plc"


def test_parse_diff_findings_extracts_added_lines_with_line_numbers() -> None:
    real_did = "did:plc:" + "q1w2e3r4" * 3
    diff = (
        "diff --git a/app.py b/app.py\n"
        "--- a/app.py\n"
        "+++ b/app.py\n"
        "@@ -10,0 +11,2 @@\n"
        "+clean = 'alice.test.invalid'\n"
        f"+leaked = '{real_did}'\n"
    )
    parsed = _parse_diff_findings(diff)
    assert list(parsed.keys()) == ["app.py"]
    assert parsed["app.py"][0].line == 12
    assert parsed["app.py"][0].category == "did_plc"


def test_cli_modes_and_scan_flag(tmp_path: Path) -> None:
    clean_file = tmp_path / "ok.txt"
    clean_file.write_text("did:plc:000000000000000000000001\n", encoding="utf-8")
    dirty_file = tmp_path / "bad.txt"
    dirty_file.write_text("did:plc:" + "m1n2b3v4" * 3 + "\n", encoding="utf-8")

    assert main(["--help"]) == 0
    assert main(["--files-only"]) == 0
    assert main(["--scan", str(clean_file)]) == 0
    assert main([f"--scan={dirty_file}"]) == 1
    assert main(["--scan"]) == 1
    assert check_privacy(scan_path=str(tmp_path / "missing.txt")) == 1
