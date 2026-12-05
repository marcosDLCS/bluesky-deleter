"""Tests for the dry-run and deletion workflow runner in src.runner."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import httpx

from src.client import AtProtoClient
from src.domain import DeletionCriteria, RecordType
from src.runner import run_deletion_workflow

SYNTHETIC_DID = "did:plc:000000000000000000000001"
SYNTHETIC_HANDLE = "alice.test.invalid"
SYNTHETIC_PW = "test-pass-1234-5678"


def _make_mock_transport(
    *,
    pinned_rkey: str | None = None,
    posts: list[dict[str, object]] | None = None,
    likes: list[dict[str, object]] | None = None,
    fail_delete_rkey: str | None = None,
    calls_log: list[str] | None = None,
) -> httpx.MockTransport:
    post_items = posts or []
    like_items = likes or []

    def handler(request: httpx.Request) -> httpx.Response:
        if calls_log is not None:
            calls_log.append(request.url.path)

        if request.url.path == "/xrpc/com.atproto.server.createSession":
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
            body: dict[str, object] = {}
            if pinned_rkey is not None:
                body["pinnedPost"] = {
                    "uri": f"at://{SYNTHETIC_DID}/app.bsky.feed.post/{pinned_rkey}"
                }
            return httpx.Response(200, json=body)
        if request.url.path == "/xrpc/com.atproto.repo.listRecords":
            collection = request.url.params["collection"]
            if collection == "app.bsky.feed.post":
                return httpx.Response(200, json={"records": post_items})
            if collection == "app.bsky.feed.like":
                return httpx.Response(200, json={"records": like_items})
            return httpx.Response(200, json={"records": []})
        if request.url.path == "/xrpc/com.atproto.repo.applyWrites":
            payload = json.loads(request.content.decode("utf-8"))
            if fail_delete_rkey and any(w["rkey"] == fail_delete_rkey for w in payload["writes"]):
                return httpx.Response(400, json={"error": "InvalidRequest", "message": "Partial"})
            return httpx.Response(200, json={})
        if request.url.path == "/xrpc/com.atproto.repo.deleteRecord":
            payload = json.loads(request.content.decode("utf-8"))
            if payload["rkey"] == fail_delete_rkey:
                return httpx.Response(400, json={"error": "RecordNotFound", "message": "Missing"})
            return httpx.Response(200, json={})
        return httpx.Response(404)

    return httpx.MockTransport(handler)


def _post_item(rkey: str, created_at: str) -> dict[str, object]:
    return {
        "uri": f"at://{SYNTHETIC_DID}/app.bsky.feed.post/{rkey}",
        "cid": f"cid-{rkey}",
        "value": {"text": f"post {rkey}", "createdAt": created_at},
    }


def _like_item(rkey: str, created_at: str) -> dict[str, object]:
    return {
        "uri": f"at://{SYNTHETIC_DID}/app.bsky.feed.like/{rkey}",
        "cid": f"cid-{rkey}",
        "value": {
            "createdAt": created_at,
            "subject": {"uri": f"at://{SYNTHETIC_DID}/app.bsky.feed.post/3kref"},
        },
    }


def test_dry_run_skips_deletion_and_reports_stats() -> None:
    calls: list[str] = []
    fetch_progress: list[int] = []
    delete_progress: list[int] = []

    transport = _make_mock_transport(
        pinned_rkey="3kpinned",
        posts=[
            _post_item("3kpinned", "2026-01-01T00:00:00Z"),
            _post_item("3kold", "2026-01-02T00:00:00Z"),
            _post_item("3knew", "2026-11-20T00:00:00Z"),
        ],
        likes=[_like_item("3klikeold", "2026-02-01T00:00:00Z")],
        calls_log=calls,
    )

    now = datetime(2026, 12, 5, 0, 0, tzinfo=UTC)
    criteria = DeletionCriteria(
        record_types=frozenset({RecordType.POST, RecordType.LIKE}),
        keep_days=90,
        keep_pinned=True,
    )

    with AtProtoClient(transport=transport) as client:
        client.login(SYNTHETIC_HANDLE, SYNTHETIC_PW)
        outcome = run_deletion_workflow(
            client,
            criteria,
            execute=False,
            now=now,
            on_fetch_progress=fetch_progress.append,
            on_delete_progress=delete_progress.append,
        )

    assert "/xrpc/com.atproto.repo.applyWrites" not in calls
    assert "/xrpc/com.atproto.repo.deleteRecord" not in calls
    assert fetch_progress == [3, 1]
    assert delete_progress == []

    stats = outcome.stats
    assert stats.dry_run is True
    assert stats.scanned == 4
    assert stats.kept == 2
    assert stats.protected == 1
    assert stats.targeted == 2
    assert stats.deleted == 0
    assert stats.failed == 0
    assert stats.by_type[RecordType.POST] == (2, 1)
    assert stats.by_type[RecordType.LIKE] == (0, 1)


def test_execute_deletes_and_aggregates_partial_failures() -> None:
    delete_progress: list[int] = []
    transport = _make_mock_transport(
        posts=[
            _post_item("3kok", "2026-01-01T00:00:00Z"),
            _post_item("3kfail", "2026-01-02T00:00:00Z"),
        ],
        likes=[_like_item("3klike", "2026-01-03T00:00:00Z")],
        fail_delete_rkey="3kfail",
    )

    now = datetime(2026, 12, 5, 0, 0, tzinfo=UTC)
    criteria = DeletionCriteria(
        record_types=frozenset({RecordType.POST, RecordType.LIKE}),
        keep_days=90,
    )

    with AtProtoClient(batch_size=10, transport=transport) as client:
        client.login(SYNTHETIC_HANDLE, SYNTHETIC_PW)
        outcome = run_deletion_workflow(
            client,
            criteria,
            execute=True,
            now=now,
            on_delete_progress=delete_progress.append,
        )

    assert sum(delete_progress) == 3
    stats = outcome.stats
    assert stats.dry_run is False
    assert stats.targeted == 3
    assert stats.deleted == 2
    assert stats.failed == 1
    assert stats.by_type[RecordType.POST] == (0, 1)
    assert stats.by_type[RecordType.LIKE] == (0, 1)
    assert len(stats.errors) == 1
    assert "3kfail: Missing" in stats.errors[0]


def test_skips_get_profile_when_posts_not_targeted_and_aborts_on_decline() -> None:
    calls: list[str] = []
    transport = _make_mock_transport(
        likes=[_like_item("3klikeold", "2026-01-01T00:00:00Z")],
        calls_log=calls,
    )
    now = datetime(2026, 12, 5, 0, 0, tzinfo=UTC)
    criteria = DeletionCriteria(record_types=frozenset({RecordType.LIKE}), keep_days=90)

    with AtProtoClient(transport=transport) as client:
        client.login(SYNTHETIC_HANDLE, SYNTHETIC_PW)
        outcome = run_deletion_workflow(
            client,
            criteria,
            execute=True,
            now=now,
            confirm_fn=lambda _plan: False,
        )

    assert "/xrpc/app.bsky.actor.getProfile" not in calls
    assert "/xrpc/app.bsky.feed.getPosts" not in calls
    assert "/xrpc/com.atproto.repo.applyWrites" not in calls
    assert outcome.stats.dry_run is True
    assert outcome.stats.targeted == 1
    assert outcome.stats.deleted == 0


def test_lazy_like_hydration_runs_only_when_max_likes_set() -> None:
    calls: list[str] = []
    hydrated_batches: list[list[str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if request.url.path == "/xrpc/com.atproto.server.createSession":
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
            return httpx.Response(
                200,
                json={
                    "records": [
                        _post_item("3klow", "2026-01-01T00:00:00Z"),
                        _post_item("3kviral", "2026-01-02T00:00:00Z"),
                        _post_item("3krecent", "2026-12-01T00:00:00Z"),
                    ]
                },
            )
        if request.url.path == "/xrpc/app.bsky.feed.getPosts":
            uris = request.url.params.get_list("uris")
            hydrated_batches.append(uris)
            return httpx.Response(
                200,
                json={
                    "posts": [
                        {
                            "uri": f"at://{SYNTHETIC_DID}/app.bsky.feed.post/3klow",
                            "likeCount": 1,
                        },
                        {
                            "uri": f"at://{SYNTHETIC_DID}/app.bsky.feed.post/3kviral",
                            "likeCount": 40,
                        },
                    ]
                },
            )
        return httpx.Response(404)

    now = datetime(2026, 12, 5, 0, 0, tzinfo=UTC)
    with AtProtoClient(transport=httpx.MockTransport(handler)) as client:
        client.login(SYNTHETIC_HANDLE, SYNTHETIC_PW)
        # Without max_likes -> zero getPosts calls
        plain_outcome = run_deletion_workflow(
            client,
            DeletionCriteria(record_types=frozenset({RecordType.POST}), keep_days=90),
            now=now,
        )
        assert plain_outcome.stats.targeted == 2
        assert "/xrpc/app.bsky.feed.getPosts" not in calls

        # With max_likes -> hydrates only the 2 candidate URIs (skips recent post)
        liked_outcome = run_deletion_workflow(
            client,
            DeletionCriteria(record_types=frozenset({RecordType.POST}), keep_days=90, max_likes=5),
            now=now,
        )
        assert liked_outcome.stats.targeted == 1
        assert hydrated_batches == [
            [
                f"at://{SYNTHETIC_DID}/app.bsky.feed.post/3klow",
                f"at://{SYNTHETIC_DID}/app.bsky.feed.post/3kviral",
            ]
        ]
