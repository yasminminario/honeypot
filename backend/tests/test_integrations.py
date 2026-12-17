from datetime import datetime, timedelta, timezone
from hashlib import pbkdf2_hmac, sha256
import json
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete, func, select

from backend.app.auth import signer
from backend.app.config import COOKIE
from backend.app.dataset_sources import (
    COWRIE_DATASET_ID,
    SYNTHETIC_DATASET_ID,
    external_dataset_id,
)
from backend.app.db import engine
from backend.app.main import app
from backend.app.models import Dataset, Event
from backend.app.services.findings import evaluate_findings
from backend.app.services.integrations import rate_limiter

INGEST_URL = "/api/v1/integrations/auth-events"
BATCH_URL = "/api/v1/integrations/auth-events/batch"
BASE_TIME = datetime(2026, 12, 14, 10, 0, 0, tzinfo=timezone.utc)


def _pbkdf2_hash(token: str) -> str:
    salt = b"\x01" * 16
    digest = pbkdf2_hmac("sha256", token.encode("utf-8"), salt, 600_000)
    return f"{salt.hex()}:{digest.hex()}"


@pytest.fixture
def integration_env(monkeypatch):
    source_a = f"portal-a-{uuid4().hex[:8]}"
    source_b = f"portal-b-{uuid4().hex[:8]}"
    token_a = f"tok-a-{uuid4().hex}"
    token_b = f"tok-b-{uuid4().hex}"

    clients_cfg = [
        {
            "source_id": source_a,
            "dataset_name": "Portal A Auth",
            "token_sha256": sha256(token_a.encode("utf-8")).hexdigest(),
            "allowed_metadata_keys": ["auth_method", "mfa_required", "attempt"],
        },
        {
            "source_id": source_b,
            "dataset_name": "Portal B Auth",
            "token_hash": _pbkdf2_hash(token_b),
        },
    ]
    monkeypatch.setenv("INTEGRATION_CLIENTS_JSON", json.dumps(clients_cfg))
    monkeypatch.setenv("DEMO_USERNAME", "operator")
    monkeypatch.setenv("SESSION_SIGNING_KEY", "synthetic-integrations-test-key")
    rate_limiter.reset()

    dataset_ids = [external_dataset_id(source_a), external_dataset_id(source_b)]
    try:
        yield {
            "source_a": source_a,
            "source_b": source_b,
            "token_a": token_a,
            "token_b": token_b,
            "dataset_a": dataset_ids[0],
            "dataset_b": dataset_ids[1],
        }
    finally:
        rate_limiter.reset()
        with engine().begin() as db:
            db.execute(delete(Dataset).where(Dataset.id.in_(dataset_ids)))


@pytest.fixture
def client(integration_env):
    with TestClient(app, base_url="http://localhost:8000") as test_client:
        yield test_client


def _auth_headers(token: str, source_id: str | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {token}"}
    if source_id is not None:
        headers["X-Integration-Source"] = source_id
    return headers


def _sample_event(event_id: str, offset_seconds: int = 0, **overrides) -> dict:
    payload = {
        "external_event_id": event_id,
        "timestamp": (BASE_TIME + timedelta(seconds=offset_seconds)).isoformat(),
        "event_type": "auth.login.failed",
        "outcome": "failed",
        "source_ip": "198.51.100.15",
        "username": "user_alpha",
        "correlation_id": "corr-001",
        "metadata": {"auth_method": "password"},
    }
    payload.update(overrides)
    return payload


def test_integration_auth_rejects_unauthorized_and_mismatched_source(client, integration_env):
    payload = _sample_event("evt-unauth-1")
    assert client.post(INGEST_URL, json=payload).status_code == 401
    assert client.post(INGEST_URL, json=payload, headers=_auth_headers("wrong-token")).status_code == 401

    # Operator cookie alone must not authenticate server-to-server integration calls.
    client.cookies.set(COOKIE, signer().dumps("operator"))
    assert client.post(INGEST_URL, json=payload).status_code == 401
    client.cookies.clear()

    # Token for source_a cannot submit under source_b header or body.
    assert (
        client.post(
            INGEST_URL,
            json=payload,
            headers=_auth_headers(integration_env["token_a"], integration_env["source_b"]),
        ).status_code
        == 403
    )
    assert (
        client.post(
            INGEST_URL,
            json=_sample_event("evt-mismatch-body", source_id=integration_env["source_b"]),
            headers=_auth_headers(integration_env["token_a"]),
        ).status_code
        == 403
    )


def test_nonlocal_http_rejected_while_https_allowed(integration_env):
    payload = _sample_event("evt-https-1")
    headers = _auth_headers(integration_env["token_a"])
    with TestClient(app, base_url="http://api.example.test") as remote_http:
        resp = remote_http.post(INGEST_URL, json=payload, headers=headers)
        assert resp.status_code == 403

    with TestClient(app, base_url="https://api.example.test") as remote_https:
        resp = remote_https.post(INGEST_URL, json=payload, headers=headers)
        assert resp.status_code == 201


def test_payload_limit_and_rate_limiting(client, integration_env, monkeypatch):
    headers = _auth_headers(integration_env["token_a"])

    monkeypatch.setenv("INTEGRATION_MAX_PAYLOAD_BYTES", "150")
    oversized = client.post(INGEST_URL, json=_sample_event("evt-big", username="x" * 200), headers=headers)
    assert oversized.status_code == 413

    monkeypatch.setenv("INTEGRATION_MAX_PAYLOAD_BYTES", "131072")
    monkeypatch.setenv("INTEGRATION_RATE_LIMIT_PER_MINUTE", "2")
    rate_limiter.reset()
    assert client.post(INGEST_URL, json=_sample_event("evt-rl-1"), headers=headers).status_code == 201
    assert client.post(INGEST_URL, json=_sample_event("evt-rl-2"), headers=headers).status_code == 201
    limited = client.post(INGEST_URL, json=_sample_event("evt-rl-3"), headers=headers)
    assert limited.status_code == 429
    assert "retry-after" in {k.lower() for k in limited.headers}


@pytest.mark.parametrize(
    "bad_payload",
    [
        _sample_event("evt-bad-1", password="secret-password"),
        _sample_event("evt-bad-2", metadata={"password": "leak"}),
        _sample_event("evt-bad-3", metadata={"access_token": "jwt-leak"}),
        _sample_event("evt-bad-4", metadata={"unapproved_key": "x"}),
        _sample_event("evt-bad-5", timestamp="2026-12-14T10:00:00"),
        _sample_event("evt-bad-6", source_ip="fe80::1%eth0"),
        _sample_event("evt-bad-7", source_ip="198.51.100.0/24"),
        _sample_event("evt-bad-8", username="bad\x00user"),
        _sample_event("evt-bad-9", event_type="bad event type!"),
    ],
)
def test_validation_rejects_secrets_and_malformed_fields(client, integration_env, bad_payload):
    resp = client.post(
        INGEST_URL,
        json=bad_payload,
        headers=_auth_headers(integration_env["token_a"]),
    )
    assert resp.status_code == 422


def test_ingestion_normalizes_utc_deduplicates_and_isolates_datasets(client, integration_env):
    tz_plus2 = timezone(timedelta(hours=2))
    event_a = _sample_event(
        "evt-norm-1",
        timestamp=datetime(2026, 12, 14, 12, 0, 0, tzinfo=tz_plus2).isoformat(),
        correlation_id=None,
    )
    headers_a = _auth_headers(integration_env["token_a"], integration_env["source_a"])
    headers_b = _auth_headers(integration_env["token_b"], integration_env["source_b"])

    first = client.post(INGEST_URL, json=event_a, headers=headers_a)
    assert first.status_code == 201, first.text
    first_body = first.json()
    assert first_body["status"] == "created"
    assert first_body["dataset_id"] == str(integration_env["dataset_a"])
    assert first_body["occurred_at"].startswith("2026-12-14T10:00:00")

    # Idempotent retry produces 200 duplicate without inserting a second row.
    retry = client.post(INGEST_URL, json=event_a, headers=headers_a)
    assert retry.status_code == 200
    assert retry.json()["status"] == "duplicate"
    assert retry.json()["event_id"] == first_body["event_id"]

    # Batch ingestion on source_b using PBKDF2 token_hash routes only to dataset_b.
    batch_resp = client.post(
        BATCH_URL,
        json={
            "events": [
                _sample_event("evt-b-1", offset_seconds=1, correlation_id="b-sess-1"),
                _sample_event("evt-b-1", offset_seconds=1, correlation_id="b-sess-1"),
                _sample_event("evt-b-2", offset_seconds=2, outcome="successful", event_type="auth.login.success", correlation_id="b-sess-1"),
            ]
        },
        headers=headers_b,
    )
    assert batch_resp.status_code == 201, batch_resp.text
    assert batch_resp.json()["created_count"] == 2
    assert batch_resp.json()["duplicate_count"] == 1
    assert batch_resp.json()["dataset_id"] == str(integration_env["dataset_b"])

    with engine().connect() as db:
        count_a = db.scalar(select(func.count()).select_from(Event).where(Event.dataset_id == integration_env["dataset_a"]))
        count_b = db.scalar(select(func.count()).select_from(Event).where(Event.dataset_id == integration_env["dataset_b"]))
        cowrie_leak = db.scalar(select(func.count()).select_from(Event).where(Event.dataset_id == COWRIE_DATASET_ID, Event.session_key == "b-sess-1"))
        synthetic_leak = db.scalar(select(func.count()).select_from(Event).where(Event.dataset_id == SYNTHETIC_DATASET_ID, Event.session_key == "b-sess-1"))
        assert count_a == 1
        assert count_b == 2
        assert cowrie_leak == 0
        assert synthetic_leak == 0


def test_external_dataset_analytics_findings_and_reports_compatibility(client, integration_env):
    headers_a = _auth_headers(integration_env["token_a"], integration_env["source_a"])
    batch = [
        _sample_event(
            f"evt-flow-{i}",
            offset_seconds=i * 15,
            event_type="auth.login.failed",
            outcome="failed",
            source_ip="198.51.100.88",
            username="victim_id_42",
            correlation_id="flow-42",
        )
        for i in range(5)
    ] + [
        _sample_event(
            "evt-flow-success",
            offset_seconds=90,
            event_type="auth.login.success",
            outcome="successful",
            source_ip="198.51.100.88",
            username="victim_id_42",
            correlation_id="flow-42",
        )
    ]
    ingest_resp = client.post(BATCH_URL, json={"events": batch}, headers=headers_a)
    assert ingest_resp.status_code == 201, ingest_resp.text
    dataset_id = str(integration_env["dataset_a"])

    # Switch to operator session cookie for dashboard/investigation endpoints.
    client.cookies.set(COOKIE, signer().dumps("operator"))

    datasets_resp = client.get("/api/v1/datasets")
    assert datasets_resp.status_code == 200
    ds_map = {item["id"]: item for item in datasets_resp.json()}
    assert ds_map[dataset_id]["source_type"] == "external"
    assert ds_map[dataset_id]["event_count"] == 6
    assert ds_map[dataset_id]["last_ingested_at"] is not None

    summary_resp = client.get(f"/api/v1/datasets/{dataset_id}/summary")
    assert summary_resp.status_code == 200
    assert summary_resp.json()["event_count"] == 6
    assert summary_resp.json()["session_count"] == 1
    assert summary_resp.json()["failed_login_count"] == 5
    assert summary_resp.json()["successful_login_count"] == 1

    events_resp = client.get(f"/api/v1/datasets/{dataset_id}/events")
    assert events_resp.status_code == 200
    assert events_resp.json()["total"] == 6

    session_resp = client.get(f"/api/v1/datasets/{dataset_id}/sessions/flow-42")
    assert session_resp.status_code == 200
    assert session_resp.json()["failed_login_count"] == 5
    assert session_resp.json()["successful_login_count"] == 1

    findings_resp = client.get(f"/api/v1/datasets/{dataset_id}/findings")
    assert findings_resp.status_code == 200, findings_resp.text
    findings_body = findings_resp.json()
    assert findings_body["summary"]["by_rule"] == {"F-01": 1, "F-02": 1, "F-03": 1}
    assert "real application outcomes" in findings_body["limitations"].lower()
    f03 = next(item for item in findings_body["items"] if item["rule"] == "F-03")
    assert f03["evidence_session_keys"] == ["flow-42"]
    assert "honeypot" not in f03["title"].lower()
    assert "simulated" not in f03["title"].lower()
    assert "not a honeypot simulation" in f03["simulated_success_label"].lower()
    assert "not a confirmed compromise" in f03["description"].lower()

    csv_resp = client.get(f"/api/v1/datasets/{dataset_id}/export", params={"format": "csv"})
    assert csv_resp.status_code == 200
    assert "auth.login.success" in csv_resp.text

    pdf_resp = client.get(f"/api/v1/datasets/{dataset_id}/export", params={"format": "pdf"})
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF-")


def test_evaluate_findings_external_source_unit():
    ds_id = uuid4()

    class _Row:
        def __init__(self, idx: int, outcome_flag: bool):
            self.id = uuid4()
            self.dataset_id = ds_id
            self.occurred_at = BASE_TIME + timedelta(seconds=idx * 20)
            self.event_type = "auth.login.success" if outcome_flag else "auth.login.failed"
            self.source_ip = "198.51.100.99"
            self.username = "ext_user"
            self.simulated_success = outcome_flag

    rows = [_Row(i, False) for i in range(5)] + [_Row(5, True)]
    report = evaluate_findings(ds_id, rows, source_type="external")
    assert report.summary.by_rule == {"F-01": 1, "F-02": 1, "F-03": 1}
    f03 = next(item for item in report.items if item.rule == "F-03")
    assert "honeypot" not in f03.title.lower()
    assert "not a honeypot simulation" in (f03.simulated_success_label or "").lower()
