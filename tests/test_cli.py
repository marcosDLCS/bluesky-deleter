"""CLI tests for the single-command Typer entry point in src.cli."""

from __future__ import annotations

import json

import httpx
import pytest
from typer.testing import CliRunner

import src.cli as cli_module
from src.client import AtProtoClient
from src.presentation.console import create_console
from src.version import get_version

SYNTHETIC_DID = "did:plc:000000000000000000000001"
SYNTHETIC_HANDLE = "alice.test.invalid"
SYNTHETIC_PW = "test-pass-1234-5678"

runner = CliRunner()


def _make_mock_client(
    deleted_rkeys: list[str],
    *,
    fail_login_with_secret: str | None = None,
) -> AtProtoClient:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/xrpc/com.atproto.server.createSession":
            if fail_login_with_secret:
                return httpx.Response(
                    500,
                    json={"message": f"Upstream failed with {fail_login_with_secret}"},
                )
            return httpx.Response(
                200,
                json={
                    "did": SYNTHETIC_DID,
                    "handle": SYNTHETIC_HANDLE,
                    "accessJwt": "mock-access",
                    "refreshJwt": "mock-refresh",
                },
            )
        if request.url.path == "/xrpc/app.bsky.actor.getProfile":
            return httpx.Response(200, json={})
        if request.url.path == "/xrpc/com.atproto.repo.listRecords":
            collection = request.url.params["collection"]
            if collection == "app.bsky.feed.post":
                return httpx.Response(
                    200,
                    json={
                        "records": [
                            {
                                "uri": f"at://{SYNTHETIC_DID}/app.bsky.feed.post/3kold1",
                                "cid": "cid-1",
                                "value": {"text": "Old post", "createdAt": "2020-01-01T00:00:00Z"},
                            }
                        ]
                    },
                )
            return httpx.Response(200, json={"records": []})
        if request.url.path == "/xrpc/com.atproto.repo.applyWrites":
            payload = json.loads(request.content.decode("utf-8"))
            for item in payload["writes"]:
                deleted_rkeys.append(item["rkey"])
            return httpx.Response(200, json={})
        return httpx.Response(404)

    return AtProtoClient(transport=httpx.MockTransport(handler), sleep_fn=lambda _d: None)


def test_help_and_version_flags() -> None:
    help_res = runner.invoke(cli_module.app, ["-h"])
    assert help_res.exit_code == 0
    assert "--keep-days" in help_res.output
    assert "--execute" in help_res.output

    ver_res = runner.invoke(cli_module.app, ["--version"])
    assert ver_res.exit_code == 0
    assert get_version() in ver_res.output


def test_missing_rule_or_handle_exits_with_code_1() -> None:
    no_rule = runner.invoke(cli_module.app, ["--handle", SYNTHETIC_HANDLE])
    assert no_rule.exit_code == 1
    assert "Specify at least one date/retention rule" in no_rule.output

    no_handle = runner.invoke(cli_module.app, ["--keep-days", "90"], env={"BLUESKY_HANDLE": ""})
    assert no_handle.exit_code == 1
    assert "handle is required" in no_handle.output


def test_dry_run_skips_deletion_and_renders_stats(monkeypatch: pytest.MonkeyPatch) -> None:
    deleted: list[str] = []
    monkeypatch.setattr(cli_module, "console", create_console(width=80))
    monkeypatch.setattr(cli_module, "_create_client", lambda _pds: _make_mock_client(deleted))

    result = runner.invoke(
        cli_module.app,
        ["--handle", SYNTHETIC_HANDLE, "--keep-days", "90"],
        env={"BLUESKY_APP_PASSWORD": SYNTHETIC_PW},
    )

    assert result.exit_code == 0
    assert deleted == []
    assert "DRY-RUN PREVIEW" in result.output
    assert "DRY-RUN COMPLETE" in result.output


def test_execute_declined_confirmation_aborts_safely(monkeypatch: pytest.MonkeyPatch) -> None:
    deleted: list[str] = []
    monkeypatch.setattr(cli_module, "console", create_console(width=80))
    monkeypatch.setattr(cli_module, "_create_client", lambda _pds: _make_mock_client(deleted))

    result = runner.invoke(
        cli_module.app,
        ["--handle", SYNTHETIC_HANDLE, "--keep-days", "90", "--execute"],
        input="n\n",
        env={"BLUESKY_APP_PASSWORD": SYNTHETIC_PW},
    )

    assert result.exit_code == 0
    assert deleted == []
    assert "Aborted: no records were deleted" in result.output


def test_execute_with_yes_deletes_and_renders_stats(monkeypatch: pytest.MonkeyPatch) -> None:
    deleted: list[str] = []
    monkeypatch.setattr(cli_module, "console", create_console(width=80))
    monkeypatch.setattr(cli_module, "_create_client", lambda _pds: _make_mock_client(deleted))

    result = runner.invoke(
        cli_module.app,
        ["--handle", SYNTHETIC_HANDLE, "--keep-days", "90", "--execute", "--yes"],
        env={"BLUESKY_APP_PASSWORD": SYNTHETIC_PW},
    )

    assert result.exit_code == 0
    assert deleted == ["3kold1"]
    assert "DELETION COMPLETE" in result.output


def test_error_output_redacts_app_password(monkeypatch: pytest.MonkeyPatch) -> None:
    deleted: list[str] = []
    monkeypatch.setattr(cli_module, "console", create_console(width=80))
    monkeypatch.setattr(
        cli_module,
        "_create_client",
        lambda _pds: _make_mock_client(deleted, fail_login_with_secret=SYNTHETIC_PW),
    )

    result = runner.invoke(
        cli_module.app,
        ["--handle", SYNTHETIC_HANDLE, "--keep-days", "90"],
        env={"BLUESKY_APP_PASSWORD": SYNTHETIC_PW},
    )

    assert result.exit_code == 1
    assert SYNTHETIC_PW not in result.output
    assert "[REDACTED]" in result.output


def test_cli_optional_filters_pass_through(monkeypatch: pytest.MonkeyPatch) -> None:
    deleted: list[str] = []
    monkeypatch.setattr(cli_module, "console", create_console(width=80))
    monkeypatch.setattr(cli_module, "_create_client", lambda _pds: _make_mock_client(deleted))

    result = runner.invoke(
        cli_module.app,
        [
            "--handle",
            SYNTHETIC_HANDLE,
            "--keep-days",
            "90",
            "--match-text",
            "old",
            "--exclude-text",
            "never",
            "--max-deletes",
            "1",
            "--execute",
            "--yes",
        ],
        env={"BLUESKY_APP_PASSWORD": SYNTHETIC_PW},
    )

    assert result.exit_code == 0
    assert deleted == ["3kold1"]
    assert "DELETION COMPLETE" in result.output
