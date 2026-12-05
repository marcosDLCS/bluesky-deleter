"""Lean AT Protocol XRPC client powered by httpx with pagination and rate-limit backoff."""

from __future__ import annotations

import random
import time
from collections.abc import Callable, Collection, Sequence
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from types import TracebackType

import httpx

from src.domain.exceptions import ApiError, AuthError, RateLimitError, ValidationError
from src.domain.models import AccountSession, BlueskyRecord, RecordType

TID_ALPHABET = "234567abcdefghijklmnopqrstuvwxyz"
TID_CHAR_MAP: dict[str, int] = {char: idx for idx, char in enumerate(TID_ALPHABET)}
TRANSIENT_STATUS_CODES: frozenset[int] = frozenset({500, 502, 503, 504})
DEFAULT_PDS_URL = "https://bsky.social"


def decode_tid_timestamp(rkey: str) -> datetime | None:
    """Decode an AT Protocol 13-character TID record key into a UTC datetime."""
    clean = rkey.strip()
    if len(clean) != 13 or any(char not in TID_CHAR_MAP for char in clean):
        return None

    value = 0
    for char in clean:
        value = (value << 5) | TID_CHAR_MAP[char]

    # Top bit of a valid 64-bit TID must be 0; top 53 bits hold microseconds since epoch.
    if value & (1 << 63):
        return None

    microseconds = value >> 10
    try:
        return datetime.fromtimestamp(microseconds / 1_000_000, tz=UTC)
    except OverflowError, OSError, ValueError:
        return None


def parse_record_timestamp(raw_created_at: object, rkey: str) -> datetime:
    """Parse a record's createdAt string to UTC, falling back to TID decoding."""
    if isinstance(raw_created_at, str) and raw_created_at.strip():
        candidate = raw_created_at.strip()
        if candidate.endswith(("Z", "z")):
            candidate = candidate[:-1] + "+00:00"
        try:
            parsed = datetime.fromisoformat(candidate)
            if parsed.tzinfo is None or parsed.utcoffset() is None:
                return parsed.replace(tzinfo=UTC)
            return parsed.astimezone(UTC)
        except ValueError:
            pass

    tid_dt = decode_tid_timestamp(rkey)
    if tid_dt is not None:
        return tid_dt

    raise ValidationError(f"Unable to parse timestamp for record '{rkey}'.")


def extract_rkey(uri: str) -> str:
    """Extract the record key (rkey) from an at:// URI."""
    if not uri.startswith("at://"):
        raise ValidationError(f"Invalid AT-URI '{uri}'.")
    parts = uri[5:].split("/")
    if len(parts) != 3 or any(not part for part in parts):
        raise ValidationError(f"Invalid AT-URI '{uri}'.")
    return parts[2]


def _extract_error_payload(response: httpx.Response) -> tuple[str, str]:
    """Return (error_code, error_message) from an XRPC JSON error body if present."""
    try:
        data = response.json()
    except ValueError:
        return "", response.text.strip() or f"HTTP {response.status_code}"

    if isinstance(data, dict):
        code = str(data.get("error", ""))
        message = str(data.get("message", "") or code or f"HTTP {response.status_code}")
        return code, message
    return "", f"HTTP {response.status_code}"


def _extract_subject_uri(value: dict[str, object]) -> str | None:
    """Extract subject.uri from like or repost record payloads."""
    subject = value.get("subject")
    if isinstance(subject, dict):
        uri = subject.get("uri")
        if isinstance(uri, str) and uri:
            return uri
    return None


class AtProtoClient:
    """Synchronous AT Protocol XRPC client with pagination, batch deletes, and backoff."""

    def __init__(
        self,
        pds_url: str = DEFAULT_PDS_URL,
        *,
        timeout: float = 30.0,
        max_retries: int = 4,
        base_backoff: float = 1.0,
        max_backoff: float = 30.0,
        batch_size: int = 50,
        transport: httpx.BaseTransport | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        clock_fn: Callable[[], float] = time.time,
        jitter_fn: Callable[[float], float] | None = None,
    ) -> None:
        self.pds_url = pds_url.rstrip("/")
        self.max_retries = max(0, max_retries)
        self.base_backoff = max(0.0, base_backoff)
        self.max_backoff = max(0.1, max_backoff)
        self.batch_size = max(1, min(200, batch_size))
        self._sleep = sleep_fn
        self._clock = clock_fn
        self._jitter = jitter_fn or (lambda delay: random.uniform(0.0, min(1.0, delay * 0.25)))
        self._session: AccountSession | None = None
        self._http = httpx.Client(
            base_url=self.pds_url,
            timeout=timeout,
            transport=transport,
        )

    @property
    def session(self) -> AccountSession | None:
        """Return the active authenticated session, if logged in."""
        return self._session

    def __enter__(self) -> AtProtoClient:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        """Close the underlying httpx Client."""
        self._http.close()

    def login(self, identifier: str, app_password: str) -> AccountSession:
        """Authenticate against com.atproto.server.createSession."""
        clean_id = identifier.strip()
        if not clean_id or not app_password:
            raise AuthError("Bluesky handle and App Password are required.")

        try:
            response = self._request(
                "POST",
                "/xrpc/com.atproto.server.createSession",
                json={"identifier": clean_id, "password": app_password},
                auth_required=False,
                auto_refresh=False,
            )
        except ApiError as err:
            if err.status_code in (400, 401, 403):
                raise AuthError(f"Authentication failed for '{clean_id}': {err}") from err
            raise

        data = response.json()
        if not isinstance(data, dict) or not data.get("did") or not data.get("accessJwt"):
            raise AuthError("Malformed session response from AT Protocol server.")

        self._session = AccountSession(
            did=str(data["did"]),
            handle=str(data.get("handle") or clean_id),
            access_jwt=str(data["accessJwt"]),
            refresh_jwt=str(data.get("refreshJwt", "")),
            pds_url=self.pds_url,
        )
        return self._session

    def refresh_session(self) -> AccountSession:
        """Refresh the active session JWT using com.atproto.server.refreshSession."""
        if self._session is None or not self._session.refresh_jwt:
            raise AuthError("No active refresh token is available.")

        try:
            response = self._request(
                "POST",
                "/xrpc/com.atproto.server.refreshSession",
                bearer_override=self._session.refresh_jwt,
                auth_required=False,
                auto_refresh=False,
            )
        except ApiError as err:
            raise AuthError(f"Session refresh failed: {err}") from err

        data = response.json()
        if not isinstance(data, dict) or not data.get("accessJwt"):
            raise AuthError("Malformed refreshSession response from AT Protocol server.")

        self._session = AccountSession(
            did=str(data.get("did") or self._session.did),
            handle=str(data.get("handle") or self._session.handle),
            access_jwt=str(data["accessJwt"]),
            refresh_jwt=str(data.get("refreshJwt") or self._session.refresh_jwt),
            pds_url=self.pds_url,
        )
        return self._session

    def get_pinned_post_uri(self, actor: str | None = None) -> str | None:
        """Fetch the account profile and return its pinned post AT-URI, if set."""
        target = actor or (self._session.did if self._session else None)
        if not target:
            raise AuthError("Must be logged in or specify an actor to query profile.")

        response = self._request(
            "GET",
            "/xrpc/app.bsky.actor.getProfile",
            params={"actor": target},
        )
        data = response.json()
        if isinstance(data, dict):
            pinned = data.get("pinnedPost")
            if isinstance(pinned, dict):
                uri = pinned.get("uri")
                if isinstance(uri, str) and uri:
                    return uri
        return None

    def get_post_like_counts(self, uris: Sequence[str]) -> dict[str, int]:
        """Hydrate likeCount for post/reply AT-URIs in 25-URI app.bsky.feed.getPosts batches."""
        unique_uris = list(dict.fromkeys(uri for uri in uris if uri))
        if not unique_uris:
            return {}

        counts: dict[str, int] = {}
        for start in range(0, len(unique_uris), 25):
            chunk = unique_uris[start : start + 25]
            response = self._request(
                "GET",
                "/xrpc/app.bsky.feed.getPosts",
                params=[("uris", uri) for uri in chunk],
            )
            payload = response.json()
            raw_posts = payload.get("posts", []) if isinstance(payload, dict) else []
            if isinstance(raw_posts, list):
                for post in raw_posts:
                    if not isinstance(post, dict):
                        continue
                    uri = post.get("uri")
                    if isinstance(uri, str) and uri:
                        raw_likes = post.get("likeCount", 0)
                        counts[uri] = int(raw_likes) if isinstance(raw_likes, int | float) else 0
        return counts

    def list_records(
        self,
        collection: str,
        *,
        limit: int = 100,
        on_page: Callable[[int], None] | None = None,
    ) -> list[BlueskyRecord]:
        """Paginate all records in a repository collection for the active account."""
        if self._session is None:
            raise AuthError("Must log in before listing repository records.")

        records: list[BlueskyRecord] = []
        cursor: str | None = None
        seen_cursors: set[str] = set()
        clamped_limit = max(1, min(100, limit))

        while True:
            params: dict[str, str | int] = {
                "repo": self._session.did,
                "collection": collection,
                "limit": clamped_limit,
            }
            if cursor:
                params["cursor"] = cursor

            response = self._request(
                "GET",
                "/xrpc/com.atproto.repo.listRecords",
                params=params,
            )
            payload = response.json()
            raw_items = payload.get("records", []) if isinstance(payload, dict) else []

            page_count = 0
            if isinstance(raw_items, list):
                for item in raw_items:
                    if isinstance(item, dict):
                        records.append(self._parse_record_item(collection, item))
                        page_count += 1

            if on_page is not None and page_count:
                on_page(page_count)

            next_cursor = payload.get("cursor") if isinstance(payload, dict) else None
            if not isinstance(next_cursor, str) or not next_cursor or next_cursor in seen_cursors:
                break
            seen_cursors.add(next_cursor)
            cursor = next_cursor

        return records

    def fetch_records(
        self,
        record_types: Collection[RecordType],
        *,
        on_progress: Callable[[int], None] | None = None,
    ) -> list[BlueskyRecord]:
        """Fetch records for the requested RecordTypes, deduplicating shared collections."""
        target_types = set(record_types)
        if not target_types:
            return []

        collections: list[str] = []
        if RecordType.POST in target_types or RecordType.REPLY in target_types:
            collections.append("app.bsky.feed.post")
        if RecordType.REPOST in target_types:
            collections.append("app.bsky.feed.repost")
        if RecordType.LIKE in target_types:
            collections.append("app.bsky.feed.like")

        fetched: list[BlueskyRecord] = []
        for collection in collections:
            items = self.list_records(collection, on_page=on_progress)
            fetched.extend(item for item in items if item.record_type in target_types)
        return fetched

    def delete_record(self, record: BlueskyRecord) -> None:
        """Delete a single record via com.atproto.repo.deleteRecord."""
        if self._session is None:
            raise AuthError("Must log in before deleting records.")

        self._request(
            "POST",
            "/xrpc/com.atproto.repo.deleteRecord",
            json={
                "repo": self._session.did,
                "collection": record.collection,
                "rkey": record.rkey,
            },
        )

    def delete_records(
        self,
        records: Sequence[BlueskyRecord],
        *,
        on_progress: Callable[[int], None] | None = None,
    ) -> tuple[int, list[tuple[BlueskyRecord, str]]]:
        """Delete records in applyWrites batches, falling back to single deletes on batch errors."""
        if self._session is None:
            raise AuthError("Must log in before deleting records.")

        deleted = 0
        failures: list[tuple[BlueskyRecord, str]] = []

        for start in range(0, len(records), self.batch_size):
            batch = records[start : start + self.batch_size]
            writes = [
                {
                    "$type": "com.atproto.repo.applyWrites#delete",
                    "collection": rec.collection,
                    "rkey": rec.rkey,
                }
                for rec in batch
            ]
            try:
                self._request(
                    "POST",
                    "/xrpc/com.atproto.repo.applyWrites",
                    json={"repo": self._session.did, "writes": writes},
                )
                deleted += len(batch)
                if on_progress is not None:
                    on_progress(len(batch))
            except AuthError, RateLimitError:
                raise
            except ApiError:
                for rec in batch:
                    try:
                        self.delete_record(rec)
                        deleted += 1
                    except AuthError, RateLimitError:
                        raise
                    except ApiError as single_err:
                        failures.append((rec, str(single_err)))
                    finally:
                        if on_progress is not None:
                            on_progress(1)

        return deleted, failures

    def _parse_record_item(self, collection: str, item: dict[str, object]) -> BlueskyRecord:
        """Convert a listRecords item dict into a canonical BlueskyRecord."""
        uri = str(item.get("uri", ""))
        cid = str(item.get("cid", ""))
        rkey = extract_rkey(uri)
        raw_value = item.get("value")
        value: dict[str, object] = raw_value if isinstance(raw_value, dict) else {}

        created_at = parse_record_timestamp(value.get("createdAt"), rkey)
        text = ""
        subject_uri: str | None = None

        if collection == "app.bsky.feed.post":
            record_type = (
                RecordType.REPLY if isinstance(value.get("reply"), dict) else RecordType.POST
            )
            raw_text = value.get("text")
            text = raw_text if isinstance(raw_text, str) else ""
        elif collection == "app.bsky.feed.repost":
            record_type = RecordType.REPOST
            subject_uri = _extract_subject_uri(value)
        elif collection == "app.bsky.feed.like":
            record_type = RecordType.LIKE
            subject_uri = _extract_subject_uri(value)
        else:
            raise ValidationError(f"Unsupported collection '{collection}'.")

        return BlueskyRecord(
            uri=uri,
            cid=cid,
            rkey=rkey,
            collection=collection,
            record_type=record_type,
            created_at=created_at,
            text=text,
            subject_uri=subject_uri,
        )

    def _compute_rate_limit_delay(self, response: httpx.Response, attempt: int) -> float:
        """Compute bounded sleep duration from Retry-After, RateLimit-Reset, or backoff."""
        delay: float | None = None
        retry_after = response.headers.get("Retry-After")
        if retry_after is not None:
            stripped = retry_after.strip()
            try:
                delay = max(0.0, float(stripped))
            except ValueError:
                try:
                    dt = parsedate_to_datetime(stripped)
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=UTC)
                    delay = max(0.0, dt.timestamp() - self._clock())
                except TypeError, ValueError:
                    delay = None

        if delay is None:
            reset_raw = response.headers.get("RateLimit-Reset")
            if reset_raw is not None:
                try:
                    delay = max(0.0, float(reset_raw.strip()) - self._clock())
                except ValueError:
                    delay = None

        if delay is None:
            delay = self.base_backoff * (2**attempt)

        bounded = min(self.max_backoff, max(0.0, delay))
        jitter = max(0.0, self._jitter(bounded))
        return min(self.max_backoff, bounded + jitter)

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: Sequence[tuple[str, str | int]] | dict[str, str | int] | None = None,
        json: dict[str, object] | None = None,
        auth_required: bool = True,
        auto_refresh: bool = True,
        bearer_override: str | None = None,
    ) -> httpx.Response:
        """Execute an XRPC request with token refresh and rate-limit/transient retries."""
        refreshed_once = False

        for attempt in range(self.max_retries + 1):
            headers: dict[str, str] = {}
            token = bearer_override
            if token is None and auth_required:
                if self._session is None:
                    raise AuthError("Not authenticated. Please log in first.")
                token = self._session.access_jwt
            if token is not None:
                headers["Authorization"] = f"Bearer {token}"

            try:
                response = self._http.request(
                    method,
                    path,
                    params=params,
                    json=json,
                    headers=headers,
                )
            except httpx.RequestError as exc:
                if attempt < self.max_retries:
                    delay = min(self.max_backoff, self.base_backoff * (2**attempt))
                    self._sleep(delay)
                    continue
                raise ApiError(f"Network error communicating with {self.pds_url}: {exc}") from exc

            if response.status_code < 400:
                return response

            err_code, err_msg = _extract_error_payload(response)

            if (
                auto_refresh
                and not refreshed_once
                and (
                    response.status_code == 401
                    or (response.status_code == 400 and err_code == "ExpiredToken")
                )
            ):
                refreshed_once = True
                self.refresh_session()
                continue

            if response.status_code == 429:
                delay = self._compute_rate_limit_delay(response, attempt)
                if attempt < self.max_retries:
                    self._sleep(delay)
                    continue
                raise RateLimitError(
                    f"Rate limit exceeded on {path}: {err_msg}",
                    retry_after=delay,
                    status_code=429,
                )

            if response.status_code in TRANSIENT_STATUS_CODES and attempt < self.max_retries:
                delay = min(self.max_backoff, self.base_backoff * (2**attempt))
                self._sleep(delay)
                continue

            raise ApiError(err_msg, status_code=response.status_code)

        raise ApiError(f"Request to {path} failed after retries.")
