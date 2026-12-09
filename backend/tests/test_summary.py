from datetime import datetime, timezone
from hashlib import pbkdf2_hmac
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete, event
from sqlalchemy.orm import Session

from backend.app.db import engine
from backend.app.main import app
from backend.app.models import Dataset, Event

ORIGIN = "http://localhost:8000"
PASSWORD = "synthetic-operator-only"
ROOT = "/api/v1"


@pytest.fixture
def client(monkeypatch):
    salt = bytes(16)
    digest = pbkdf2_hmac("sha256", PASSWORD.encode(), salt, 600_000)
    monkeypatch.setenv("DEMO_PASSWORD_HASH", f"{salt.hex()}:{digest.hex()}")
    monkeypatch.setenv("DEMO_USERNAME", "operator")
    monkeypatch.setenv("SESSION_SIGNING_KEY", "synthetic-test-signing-key")
    monkeypatch.setenv("ALLOWED_ORIGINS", ORIGIN)
    with TestClient(app, base_url=ORIGIN) as test_client:
        response = test_client.post(
            f"{ROOT}/auth/login",
            headers={"Origin": ORIGIN},
            json={"username": "operator", "password": PASSWORD},
        )
        assert response.status_code == 200
        yield test_client


def create_event(
    dataset_id,
    session_key,
    occurred_at,
    *,
    username=None,
    source_ip=None,
    simulated_success=None,
):
    return Event(
        dataset_id=dataset_id,
        fingerprint=uuid4().hex * 2,
        session_key=session_key,
        occurred_at=occurred_at,
        event_type="cowrie.login" if simulated_success is not None else "cowrie.session",
        source_ip=source_ip,
        username=username,
        simulated_success=simulated_success,
        details={},
    )


def test_summary_aggregates_dataset_in_utc_and_excludes_null_groups(client):
    dataset_id, other_dataset_id = uuid4(), uuid4()
    try:
        with Session(engine()) as db:
            db.add_all(
                [
                    Dataset(id=dataset_id, name="Summary fixture", source_type="simulated"),
                    Dataset(id=other_dataset_id, name="Other fixture", source_type="simulated"),
                ]
            )
            db.add_all(
                [
                    create_event(
                        dataset_id,
                        "shared-session",
                        datetime.fromisoformat("2026-01-01T23:30:00-05:00"),
                        username="alice",
                        source_ip="192.0.2.10",
                        simulated_success=False,
                    ),
                    create_event(
                        dataset_id,
                        "shared-session",
                        datetime(2026, 1, 2, 0, 30, tzinfo=timezone.utc),
                        username="alice",
                        source_ip="192.0.2.11",
                        simulated_success=True,
                    ),
                    create_event(
                        dataset_id,
                        "null-fields",
                        datetime(2026, 1, 2, 12, tzinfo=timezone.utc),
                        simulated_success=False,
                    ),
                    create_event(
                        dataset_id,
                        "later-session",
                        datetime(2026, 1, 3, 0, tzinfo=timezone.utc),
                        username="bob",
                        source_ip="192.0.2.10",
                    ),
                    create_event(
                        dataset_id,
                        "another-session",
                        datetime(2026, 1, 3, 1, tzinfo=timezone.utc),
                        username="carol",
                        source_ip="192.0.2.12",
                    ),
                    create_event(
                        other_dataset_id,
                        "shared-session",
                        datetime(2026, 1, 2, 12, tzinfo=timezone.utc),
                        username="other",
                        source_ip="198.51.100.1",
                        simulated_success=True,
                    ),
                ]
            )
            db.commit()

        response = client.get(f"{ROOT}/datasets/{dataset_id}/summary")
        assert response.status_code == 200
        assert response.json() == {
            "event_count": 5,
            "session_count": 4,
            "failed_login_count": 2,
            "successful_login_count": 1,
            "daily_activity": [
                {"date": "2026-01-02", "event_count": 3},
                {"date": "2026-01-03", "event_count": 2},
            ],
            "top_usernames": [
                {"username": "alice", "event_count": 2},
                {"username": "bob", "event_count": 1},
                {"username": "carol", "event_count": 1},
            ],
            "top_source_ips": [
                {"source_ip": "192.0.2.10", "event_count": 2},
                {"source_ip": "192.0.2.11", "event_count": 1},
                {"source_ip": "192.0.2.12", "event_count": 1},
            ],
        }

        other_response = client.get(f"{ROOT}/datasets/{other_dataset_id}/summary")
        assert other_response.status_code == 200
        assert other_response.json()["event_count"] == 1
        assert other_response.json()["session_count"] == 1
        assert other_response.json()["top_usernames"] == [
            {"username": "other", "event_count": 1},
        ]
    finally:
        with engine().begin() as connection:
            connection.execute(delete(Event).where(Event.dataset_id.in_([dataset_id, other_dataset_id])))
            connection.execute(delete(Dataset).where(Dataset.id.in_([dataset_id, other_dataset_id])))


def test_summary_returns_explicit_empty_values_and_missing_dataset_404(client):
    dataset_id = uuid4()
    try:
        with Session(engine()) as db:
            db.add(Dataset(id=dataset_id, name="Empty fixture", source_type="simulated"))
            db.commit()

        response = client.get(f"{ROOT}/datasets/{dataset_id}/summary")
        assert response.status_code == 200
        assert response.json() == {
            "event_count": 0,
            "session_count": 0,
            "failed_login_count": 0,
            "successful_login_count": 0,
            "daily_activity": [],
            "top_usernames": [],
            "top_source_ips": [],
        }
        assert client.get(f"{ROOT}/datasets/{uuid4()}/summary").status_code == 404
    finally:
        with engine().begin() as connection:
            connection.execute(delete(Dataset).where(Dataset.id == dataset_id))


def test_summary_uses_one_snapshot_during_ingestion(client):
    dataset_id = uuid4()
    database_engine = engine()
    inserted = False

    def insert_after_counts(_connection, _cursor, statement, *_):
        nonlocal inserted
        if inserted or "AS session_count" not in statement:
            return
        with Session(database_engine) as db:
            db.add(create_event(
                dataset_id, "new-session", datetime(2026, 1, 2, tzinfo=timezone.utc),
                username="alice", source_ip="192.0.2.10", simulated_success=False,
            ))
            db.commit()
        inserted = True

    try:
        with database_engine.begin() as connection:
            connection.execute(Dataset.__table__.insert(), {
                "id": dataset_id, "name": "Snapshot fixture", "source_type": "simulated",
            })

        path = f"{ROOT}/datasets/{dataset_id}/summary"
        event.listen(database_engine, "after_cursor_execute", insert_after_counts)
        try:
            response = client.get(path)
        finally:
            event.remove(database_engine, "after_cursor_execute", insert_after_counts)

        assert inserted
        assert response.status_code == 200
        assert response.json() == {
            "event_count": 0,
            "session_count": 0,
            "failed_login_count": 0,
            "successful_login_count": 0,
            "daily_activity": [],
            "top_usernames": [],
            "top_source_ips": [],
        }

        response = client.get(path)
        assert response.status_code == 200
        assert response.json() == {
            "event_count": 1,
            "session_count": 1,
            "failed_login_count": 1,
            "successful_login_count": 0,
            "daily_activity": [{"date": "2026-01-02", "event_count": 1}],
            "top_usernames": [{"username": "alice", "event_count": 1}],
            "top_source_ips": [{"source_ip": "192.0.2.10", "event_count": 1}],
        }
    finally:
        with database_engine.begin() as connection:
            connection.execute(delete(Dataset).where(Dataset.id == dataset_id))
