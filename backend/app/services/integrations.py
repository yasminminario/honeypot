from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import pbkdf2_hmac, sha256
from hmac import compare_digest
import json
import os
import re
from threading import Lock
import time
from typing import Any
from uuid import UUID

from fastapi import HTTPException, Request
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..dataset_sources import ensure_external_dataset
from ..models import Event
from ..schemas import (
    ExternalAuthBatchResponse,
    ExternalAuthEventIn,
    ExternalAuthIngestItemResult,
    is_forbidden_secret_key,
)

SOURCE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,63}$")
LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", "testserver"})
DEFAULT_MAX_PAYLOAD_BYTES = 131_072
DEFAULT_RATE_LIMIT_PER_MINUTE = 120
DEFAULT_RATE_WINDOW_SECONDS = 60


@dataclass(frozen=True)
class IntegrationClient:
    """Trusted external application integration definition."""

    source_id: str
    dataset_name: str
    description: str | None
    token_hash: str | None
    token_sha256: str | None
    allowed_metadata_keys: frozenset[str] | None


class IntegrationRateLimiter:
    """Thread-safe sliding-window rate limiter for integration ingestion."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._buckets: dict[tuple[str, str], deque[float]] = {}

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()

    def check(self, key: tuple[str, str], limit: int, window_seconds: int) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._buckets.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                retry_after = max(1, int(window_seconds - (now - bucket[0])) + 1)
                raise HTTPException(
                    status_code=429,
                    detail="Integration rate limit exceeded",
                    headers={"Retry-After": str(retry_after)},
                )
            bucket.append(now)


rate_limiter = IntegrationRateLimiter()


def max_payload_bytes() -> int:
    raw = os.environ.get("INTEGRATION_MAX_PAYLOAD_BYTES", str(DEFAULT_MAX_PAYLOAD_BYTES))
    try:
        value = int(raw)
        return value if value > 0 else DEFAULT_MAX_PAYLOAD_BYTES
    except ValueError:
        return DEFAULT_MAX_PAYLOAD_BYTES


def rate_limit_settings() -> tuple[int, int]:
    try:
        limit = int(os.environ.get("INTEGRATION_RATE_LIMIT_PER_MINUTE", str(DEFAULT_RATE_LIMIT_PER_MINUTE)))
    except ValueError:
        limit = DEFAULT_RATE_LIMIT_PER_MINUTE
    try:
        window = int(os.environ.get("INTEGRATION_RATE_WINDOW_SECONDS", str(DEFAULT_RATE_WINDOW_SECONDS)))
    except ValueError:
        window = DEFAULT_RATE_WINDOW_SECONDS
    return max(1, limit), max(1, window)


def load_integration_clients() -> tuple[IntegrationClient, ...]:
    raw = os.environ.get("INTEGRATION_CLIENTS_JSON", "").strip()
    if not raw:
        return ()
    try:
        parsed = json.loads(raw)
    except ValueError as error:
        raise RuntimeError("Invalid INTEGRATION_CLIENTS_JSON configuration") from error
    if not isinstance(parsed, list):
        raise RuntimeError("INTEGRATION_CLIENTS_JSON must be a JSON array")

    clients: list[IntegrationClient] = []
    for entry in parsed:
        if not isinstance(entry, dict):
            raise RuntimeError("Each integration client entry must be an object")
        source_id = entry.get("source_id", "")
        if not isinstance(source_id, str) or not SOURCE_ID_RE.match(source_id):
            raise RuntimeError("Invalid integration source_id in configuration")
        token_hash = entry.get("token_hash")
        token_sha256 = entry.get("token_sha256")
        if not token_hash and not token_sha256:
            raise RuntimeError(f"Integration client '{source_id}' must configure token_hash or token_sha256")
        dataset_name = entry.get("dataset_name") or f"External Auth — {source_id}"
        description = entry.get("description")
        allowed_keys = entry.get("allowed_metadata_keys")
        allowed_set = frozenset(str(k) for k in allowed_keys) if isinstance(allowed_keys, list) else None
        clients.append(
            IntegrationClient(
                source_id=source_id,
                dataset_name=str(dataset_name)[:120],
                description=str(description) if description is not None else None,
                token_hash=str(token_hash) if token_hash else None,
                token_sha256=str(token_sha256).lower() if token_sha256 else None,
                allowed_metadata_keys=allowed_set,
            )
        )
    return tuple(clients)


def _token_matches(candidate: str, client: IntegrationClient) -> bool:
    if client.token_sha256:
        digest = sha256(candidate.encode("utf-8")).hexdigest()
        return compare_digest(digest, client.token_sha256)
    if client.token_hash and ":" in client.token_hash:
        salt_hex, expected_hex = client.token_hash.split(":", 1)
        try:
            salt = bytes.fromhex(salt_hex)
            expected = bytes.fromhex(expected_hex)
        except ValueError:
            return False
        digest = pbkdf2_hmac("sha256", candidate.encode("utf-8"), salt, 600_000)
        return compare_digest(digest, expected)
    return False


def require_https_for_nonlocal(request: Request) -> None:
    if os.environ.get("INTEGRATION_ALLOW_INSECURE_HTTP", "").lower() == "true":
        return
    scheme = request.url.scheme.lower()
    if os.environ.get("INTEGRATION_TRUST_PROXY", "").lower() == "true":
        forwarded = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
        if forwarded:
            scheme = forwarded
    if scheme == "https":
        return
    host = (request.url.hostname or request.headers.get("host", "").split(":")[0]).strip("[]").lower()
    if host in LOCAL_HOSTS:
        return
    raise HTTPException(403, "HTTPS is required for non-local integration requests")


def authenticate_integration_client(request: Request) -> IntegrationClient:
    auth_header = request.headers.get("authorization", "")
    scheme, _, token = auth_header.partition(" ")
    if scheme.lower() != "bearer" or not token or len(token) > 512:
        raise HTTPException(401, "Valid integration bearer token required")

    clients = load_integration_clients()
    matched: IntegrationClient | None = None
    for client in clients:
        if _token_matches(token, client):
            matched = client
    if matched is None:
        raise HTTPException(401, "Invalid integration credentials")

    header_source = request.headers.get("x-integration-source")
    if header_source is not None and header_source != matched.source_id:
        raise HTTPException(403, "Integration token is not authorized for the requested source")

    return matched


def check_raw_payload_for_secrets(payload: Any) -> None:
    """Reject any raw JSON payload containing forbidden secret keys anywhere in the tree."""
    if isinstance(payload, dict):
        for key, value in payload.items():
            if isinstance(key, str) and is_forbidden_secret_key(key):
                raise HTTPException(422, "Authentication secrets must not be submitted")
            check_raw_payload_for_secrets(value)
    elif isinstance(payload, list):
        for item in payload:
            check_raw_payload_for_secrets(item)


def _outcome_flag(outcome: str | None) -> bool | None:
    if outcome == "failed":
        return False
    if outcome == "successful":
        return True
    return None


def _session_key(source_id: str, item: ExternalAuthEventIn) -> str:
    if item.correlation_id:
        return item.correlation_id
    digest = sha256(f"{source_id}:{item.external_event_id}".encode("utf-8")).hexdigest()[:32]
    return f"ext-{digest}"


def _fingerprint(source_id: str, external_event_id: str) -> str:
    return sha256(json.dumps([source_id, external_event_id]).encode("utf-8")).hexdigest()


def normalize_external_event(client: IntegrationClient, item: ExternalAuthEventIn) -> dict[str, Any]:
    if item.source_id is not None and item.source_id != client.source_id:
        raise HTTPException(403, "Integration token is not authorized for the requested source")
    if client.allowed_metadata_keys is not None:
        disallowed = set(item.metadata) - client.allowed_metadata_keys
        if disallowed:
            raise HTTPException(422, "Unapproved metadata key in integration event")

    occurred_at = item.timestamp.astimezone(timezone.utc)
    source_ip = str(item.source_ip) if item.source_ip is not None else None
    safe_metadata = {key: value for key, value in sorted(item.metadata.items()) if value is not None}
    details: dict[str, Any] = {
        "source_id": client.source_id,
        "external_event_id": item.external_event_id,
    }
    if safe_metadata:
        details["metadata"] = safe_metadata

    return {
        "fingerprint": _fingerprint(client.source_id, item.external_event_id),
        "session_key": _session_key(client.source_id, item),
        "occurred_at": occurred_at,
        "event_type": item.event_type,
        "source_ip": source_ip,
        "username": item.username,
        "simulated_success": _outcome_flag(item.outcome),
        "details": details,
    }


def ingest_external_events(
    db: Session,
    client: IntegrationClient,
    items: list[ExternalAuthEventIn],
) -> ExternalAuthBatchResponse:
    """Normalize, route, deduplicate, and persist external authentication events."""
    normalized_pairs = [(item, normalize_external_event(client, item)) for item in items]

    connection = db.connection()
    dataset_id: UUID = ensure_external_dataset(
        connection,
        client.source_id,
        client.dataset_name,
        client.description,
    )

    results: list[ExternalAuthIngestItemResult] = []
    created_count = 0
    duplicate_count = 0

    for item, record in normalized_pairs:
        stmt = (
            insert(Event)
            .values(dataset_id=dataset_id, **record)
            .on_conflict_do_nothing(constraint="uq_event_dataset_fingerprint")
            .returning(Event.id, Event.occurred_at)
        )
        inserted = connection.execute(stmt).first()
        if inserted is not None:
            event_id, occurred_at = inserted
            status = "created"
            created_count += 1
        else:
            existing = connection.execute(
                select(Event.id, Event.occurred_at).where(
                    Event.dataset_id == dataset_id,
                    Event.fingerprint == record["fingerprint"],
                )
            ).one()
            event_id, occurred_at = existing
            status = "duplicate"
            duplicate_count += 1

        results.append(
            ExternalAuthIngestItemResult(
                external_event_id=item.external_event_id,
                event_id=event_id,
                dataset_id=dataset_id,
                source_id=client.source_id,
                status=status,
                occurred_at=occurred_at.astimezone(timezone.utc),
            )
        )

    db.commit()
    return ExternalAuthBatchResponse(
        dataset_id=dataset_id,
        source_id=client.source_id,
        created_count=created_count,
        duplicate_count=duplicate_count,
        items=results,
    )
