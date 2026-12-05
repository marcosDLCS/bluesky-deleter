"""Offline unit tests for AtProtoClient using httpx.MockTransport."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta, timezone

import httpx
import pytest

from src.client import (
    AtProtoClient,
    decode_tid_timestamp,
    extract_rkey,
    parse_record_timestamp,
)
from src.client.atproto import TID_ALPHABET
from src.domain import (
    ApiError,
    AuthError,
    BlueskyRecord,
    RateLimitError,
    RecordType,
    ValidationError,
)

SYNTHETIC_DID = "did:plc:000000000000000000000001"
SYNTHETIC_HANDLE = "alice.test.invalid"
SYNTHETIC_PW = "test-pass-1234-5678"


def _encode_tid(dt: datetime, clock_id: int = 42) -> str:
    """Encode a UTC datetime into a 13-character AT Protocol TID for testing."""
    us = int(dt.timestamp() * 1_000_000)
    value = (us << 10) | (clock_id & 0x3FF)
    chars: list[str] = []
    for _ in range(13):
        chars.append(TID_ALPHABET[value & 0x1F])
        value >>= 5
    return "".join(reversed(chars))


def test_timestamp_and_uri_helpers() -> None:
    dt = parse_record_timestamp("2026-06-15T12:30:00Z", "3k11111111111")
    assert dt == datetime(2026, 6, 15, 12, 30, tzinfo=UTC)

    offset_dt = parse_record_timestamp("2026-06-15T14:30:00+02:00", "3k11111111111")
    assert offset_dt == datetime(2026, 6, 15, 12, 30, tzinfo=UTC)

    # TID fallback when createdAt is missing or malformed
    target = datetime(2026, 3, 10, 8, 15, 30, tzinfo=UTC)
    tid = _encode_tid(target)
    decoded = decode_tid_timestamp(tid)
    assert decoded is not None
    assert abs((decoded - target).total_seconds()) < 0.001

    fallback = parse_record_timestamp("not-a-date", tid)
    assert abs((fallback - target).total_seconds()) < 0.001

    assert decode_tid_timestamp("bad-rkey") is None
    with pytest.raises(ValidationError, match="Unable to parse timestamp"):
        parse_record_timestamp(None, "short")

    assert extract_rkey(f"at://{SYNTHETIC_DID}/app.bsky.feed.post/3k123") == "3k123"
    with pytest.raises(ValidationError, match="Invalid AT-URI"):
        extract_rkey("https://example.invalid/post/1")


def test_login_success_and_auth_error_redacts_password() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/xrpc/com.atproto.server.createSession":
            payload = json.loads(request.content.decode("utf-8"))
            if payload["password"] == SYNTHETIC_PW:
                return httpx.Response(
                    200,
                    json={
                        "did": SYNTHETIC_DID,
                        "handle": SYNTHETIC_HANDLE,
                        "accessJwt": "mock-access-token",
                        "refreshJwt": "mock-refresh-token",
                    },
                )
            return httpx.Response(401, json={"error": "AuthenticationRequired", "message": "Bad"})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    with AtProtoClient(transport=transport) as client:
        session = client.login(SYNTHETIC_HANDLE, SYNTHETIC_PW)
        assert session.did == SYNTHETIC_DID
        assert session.handle == SYNTHETIC_HANDLE

        wrong_pw = "mock-wrong-9999-8888"
        with pytest.raises(AuthError) as exc_info:
            client.login(SYNTHETIC_HANDLE, wrong_pw)
        assert wrong_pw not in str(exc_info.value)


def test_auto_refresh_on_expired_token() -> None:
    calls: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        auth = request.headers.get("Authorization", "")
        calls.append((request.url.path, auth))

        if request.url.path == "/xrpc/com.atproto.server.createSession":
            return httpx.Response(
                200,
                json={
                    "did": SYNTHETIC_DID,
                    "handle": SYNTHETIC_HANDLE,
                    "accessJwt": "mock-access-v1",
                    "refreshJwt": "mock-refresh-v1",
                },
            )
        if request.url.path == "/xrpc/com.atproto.server.refreshSession":
            assert auth == "Bearer mock-refresh-v1"
            return httpx.Response(
                200,
                json={
                    "did": SYNTHETIC_DID,
                    "handle": SYNTHETIC_HANDLE,
                    "accessJwt": "mock-access-v2",
                    "refreshJwt": "mock-refresh-v2",
                },
            )
        if request.url.path == "/xrpc/app.bsky.actor.getProfile":
            if auth == "Bearer mock-access-v1":
                return httpx.Response(400, json={"error": "ExpiredToken", "message": "Expired"})
            return httpx.Response(
                200,
                json={"pinnedPost": {"uri": f"at://{SYNTHETIC_DID}/app.bsky.feed.post/3kpinned"}},
            )
        return httpx.Response(404)

    with AtProtoClient(transport=httpx.MockTransport(handler)) as client:
        client.login(SYNTHETIC_HANDLE, SYNTHETIC_PW)
        pinned = client.get_pinned_post_uri()
        assert pinned == f"at://{SYNTHETIC_DID}/app.bsky.feed.post/3kpinned"
        assert client.session is not None
        assert client.session.access_jwt == "mock-access-v2"


def test_list_and_fetch_records_pagination_and_classification() -> None:
    post_tid = _encode_tid(datetime(2026, 2, 1, 10, 0, tzinfo=UTC))
    reply_tid = _encode_tid(datetime(2026, 2, 2, 10, 0, tzinfo=UTC))
    seen_collections: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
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
        if request.url.path == "/xrpc/com.atproto.repo.listRecords":
            collection = request.url.params["collection"]
            cursor = request.url.params.get("cursor")
            seen_collections.append(collection)

            if collection == "app.bsky.feed.post" and cursor is None:
                return httpx.Response(
                    200,
                    json={
                        "cursor": "page2",
                        "records": [
                            {
                                "uri": f"at://{SYNTHETIC_DID}/app.bsky.feed.post/{post_tid}",
                                "cid": "cid-post",
                                "value": {"text": "Root post", "createdAt": "2026-02-01T10:00:00Z"},
                            }
                        ],
                    },
                )
            if collection == "app.bsky.feed.post" and cursor == "page2":
                return httpx.Response(
                    200,
                    json={
                        "records": [
                            {
                                "uri": f"at://{SYNTHETIC_DID}/app.bsky.feed.post/{reply_tid}",
                                "cid": "cid-reply",
                                "value": {
                                    "text": "Reply text",
                                    "reply": {"root": {}, "parent": {}},
                                },
                            }
                        ]
                    },
                )
            if collection == "app.bsky.feed.like":
                return httpx.Response(
                    200,
                    json={
                        "records": [
                            {
                                "uri": f"at://{SYNTHETIC_DID}/app.bsky.feed.like/3klike1111111",
                                "cid": "cid-like",
                                "value": {
                                    "createdAt": "2026-02-03T12:00:00+00:00",
                                    "subject": {
                                        "uri": f"at://{SYNTHETIC_DID}/app.bsky.feed.post/3kother"
                                    },
                                },
                            }
                        ]
                    },
                )
        return httpx.Response(404)

    progress_counts: list[int] = []
    with AtProtoClient(transport=httpx.MockTransport(handler)) as client:
        client.login(SYNTHETIC_HANDLE, SYNTHETIC_PW)
        records = client.fetch_records(
            [RecordType.POST, RecordType.REPLY, RecordType.LIKE],
            on_progress=progress_counts.append,
        )

    assert len(records) == 3
    assert [r.record_type for r in records] == [RecordType.POST, RecordType.REPLY, RecordType.LIKE]
    assert records[0].text == "Root post"
    assert records[1].text == "Reply text"
    assert records[2].subject_uri == f"at://{SYNTHETIC_DID}/app.bsky.feed.post/3kother"
    assert progress_counts == [1, 1, 1]
    assert seen_collections.count("app.bsky.feed.post") == 2  # Two pages, fetched once


def test_delete_records_batching_and_single_fallback() -> None:
    apply_calls: list[int] = []
    single_deletes: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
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
        if request.url.path == "/xrpc/com.atproto.repo.applyWrites":
            payload = json.loads(request.content.decode("utf-8"))
            writes = payload["writes"]
            apply_calls.append(len(writes))
            # Fail the second batch to trigger per-record fallback
            if any(w["rkey"] == "3kbad" for w in writes):
                return httpx.Response(400, json={"error": "InvalidRequest", "message": "Bad item"})
            return httpx.Response(200, json={})
        if request.url.path == "/xrpc/com.atproto.repo.deleteRecord":
            payload = json.loads(request.content.decode("utf-8"))
            rkey = payload["rkey"]
            single_deletes.append(rkey)
            if rkey == "3kbad":
                return httpx.Response(400, json={"error": "RecordNotFound", "message": "Missing"})
            return httpx.Response(200, json={})
        return httpx.Response(404)

    base_dt = datetime(2026, 1, 1, tzinfo=UTC)
    # Batch 1 (size 2): succeeds via applyWrites
    # Batch 2 (size 2): fails applyWrites -> falls back to deleteRecord (1 ok, 1 fail)
    records = [
        BlueskyRecord(
            uri=f"at://{SYNTHETIC_DID}/app.bsky.feed.post/{rkey}",
            cid=f"cid-{rkey}",
            rkey=rkey,
            collection="app.bsky.feed.post",
            record_type=RecordType.POST,
            created_at=base_dt + timedelta(days=idx),
        )
        for idx, rkey in enumerate(["3kok1", "3kok2", "3kok3", "3kbad"])
    ]

    with AtProtoClient(batch_size=2, transport=httpx.MockTransport(handler)) as client:
        client.login(SYNTHETIC_HANDLE, SYNTHETIC_PW)
        deleted, failures = client.delete_records(records)

    assert apply_calls == [2, 2]
    assert single_deletes == ["3kok3", "3kbad"]
    assert deleted == 3
    assert len(failures) == 1
    assert failures[0][0].rkey == "3kbad"
    assert "Missing" in failures[0][1]


def test_rate_limit_backoff_and_exhaustion() -> None:
    slept: list[float] = []
    attempt_counter = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempt_counter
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
        attempt_counter += 1
        if attempt_counter == 1:
            return httpx.Response(
                429, headers={"Retry-After": "2.5"}, json={"message": "Slow down"}
            )
        if attempt_counter == 2:
            return httpx.Response(
                429, headers={"RateLimit-Reset": "1004.0"}, json={"message": "Wait"}
            )
        return httpx.Response(200, json={})

    with AtProtoClient(
        max_retries=3,
        base_backoff=1.0,
        max_backoff=10.0,
        transport=httpx.MockTransport(handler),
        sleep_fn=slept.append,
        clock_fn=lambda: 1000.0,
        jitter_fn=lambda _d: 0.0,
    ) as client:
        client.login(SYNTHETIC_HANDLE, SYNTHETIC_PW)
        pinned = client.get_pinned_post_uri()
        assert pinned is None
        assert slept == [2.5, 4.0]

    # Exhausting retries raises RateLimitError
    def always_429(request: httpx.Request) -> httpx.Response:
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
        return httpx.Response(429, headers={"Retry-After": "3"}, json={"message": "Limit"})

    exhausted_sleeps: list[float] = []
    with AtProtoClient(
        max_retries=2,
        transport=httpx.MockTransport(always_429),
        sleep_fn=exhausted_sleeps.append,
        jitter_fn=lambda _d: 0.0,
    ) as client:
        client.login(SYNTHETIC_HANDLE, SYNTHETIC_PW)
        with pytest.raises(RateLimitError) as exc_info:
            client.get_pinned_post_uri()
        assert exc_info.value.status_code == 429
        assert exc_info.value.retry_after == 3.0
        assert len(exhausted_sleeps) == 2


def test_transient_server_error_raises_api_error_after_retries() -> None:
    slept: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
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
        return httpx.Response(503, json={"message": "Service Unavailable"})

    with AtProtoClient(
        max_retries=2,
        base_backoff=0.5,
        transport=httpx.MockTransport(handler),
        sleep_fn=slept.append,
    ) as client:
        client.login(SYNTHETIC_HANDLE, SYNTHETIC_PW)
        with pytest.raises(ApiError) as exc_info:
            client.get_pinned_post_uri()
        assert exc_info.value.status_code == 503
        assert slept == [0.5, 1.0]


def test_naive_timezone_in_test_helper_unused_import_guard() -> None:
    # Ensure timezone import supports non-UTC offset parsing cleanly
    plus_two = timezone(timedelta(hours=2))
    sample = datetime(2026, 5, 1, 10, 0, tzinfo=plus_two).isoformat()
    assert parse_record_timestamp(sample, "3k1") == datetime(2026, 5, 1, 8, 0, tzinfo=UTC)


def test_get_post_like_counts_batches_by_25() -> None:
    batch_sizes: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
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
        if request.url.path == "/xrpc/app.bsky.feed.getPosts":
            uris = request.url.params.get_list("uris")
            batch_sizes.append(len(uris))
            return httpx.Response(
                200,
                json={
                    "posts": [
                        {"uri": uri, "likeCount": idx} for idx, uri in enumerate(uris, start=1)
                    ]
                },
            )
        return httpx.Response(404)

    uris = [f"at://{SYNTHETIC_DID}/app.bsky.feed.post/3k{i:03d}" for i in range(28)]
    with AtProtoClient(transport=httpx.MockTransport(handler)) as client:
        client.login(SYNTHETIC_HANDLE, SYNTHETIC_PW)
        assert client.get_post_like_counts([]) == {}
        counts = client.get_post_like_counts(uris)

    assert batch_sizes == [25, 3]
    assert len(counts) == 28
    assert counts[uris[0]] == 1
    assert counts[uris[25]] == 1
