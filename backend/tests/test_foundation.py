from hashlib import pbkdf2_hmac
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete, func, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.dataset_sources import COWRIE_DATASET_ID, SYNTHETIC_DATASET_ID
from backend.app.db import engine
from backend.app.main import app
from backend.app.models import Dataset, Event, SessionBehaviorLabel
from backend.app.seed import seed
from collector.app.normalize import normalize
from collector.app.worker import persist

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
    with TestClient(app, base_url=ORIGIN) as client:
        yield client


def login(client, password=PASSWORD, origin=ORIGIN):
    return client.post(f"{ROOT}/auth/login", headers={"Origin": origin}, json={
        "username": "operator", "password": password,
    })


def test_health_and_authentication(client):
    assert client.get(f"{ROOT}/health").json() == {"status": "ok"}
    assert client.get(f"{ROOT}/datasets").status_code == 401
    assert login(client, origin="http://example.test").status_code == 403
    assert login(client, password="invalid").status_code == 401
    response = login(client)
    assert response.status_code == 200
    assert "httponly" in response.headers["set-cookie"].lower()
    assert "samesite=strict" in response.headers["set-cookie"].lower()
    assert "max-age=28800" in response.headers["set-cookie"].lower()
    assert client.get(f"{ROOT}/auth/me").json() == {"username": "operator"}
    assert client.post(f"{ROOT}/auth/logout", headers={"Origin": ORIGIN}).status_code == 204
    assert client.get(f"{ROOT}/auth/me").status_code == 401


def test_schema_and_idempotent_seed():
    assert set(inspect(engine()).get_table_names()) == {
        "alembic_version", "datasets", "events", "session_behavior_labels",
    }
    with Session(engine()) as db:
        statement = select(func.count()).select_from(Event).where(
            Event.dataset_id == SYNTHETIC_DATASET_ID, Event.session_key.like("synthetic-%"),
        )
        assert db.scalar(statement) == 120
        assert db.scalar(
            select(func.count()).select_from(SessionBehaviorLabel).where(
                SessionBehaviorLabel.dataset_id == SYNTHETIC_DATASET_ID,
            )
        ) == 65
        seed()
        assert db.scalar(statement) == 120
        with pytest.raises(IntegrityError):
            db.add(Dataset(name="Invalid", source_type="unknown"))
            db.flush()


def test_ingestion_deduplicates_and_api_scopes_events(client):
    session_key = str(uuid4())
    record = normalize((
        '{"eventid":"cowrie.login.success","timestamp":"2026-12-01T10:00:00Z",'
        '"session":"' + session_key + '","src_ip":"192.0.2.21","username":"student","password":"discard-this"}'
    ).encode())
    other_dataset = uuid4()
    try:
        persist(record)
        persist(record)
        with Session(engine()) as db:
            events = db.scalars(select(Event).where(Event.session_key == session_key)).all()
            assert len(events) == 1
            assert events[0].details == {}
            event_id = events[0].id
            db.add(Dataset(id=other_dataset, name="Other test dataset", source_type="synthetic"))
            db.flush()
            isolated_event = Event(dataset_id=other_dataset, **record)
            db.add(isolated_event)
            db.flush()
            isolated_event_id = isolated_event.id
            db.commit()

        assert login(client).status_code == 200
        assert any(row["id"] == str(COWRIE_DATASET_ID) for row in client.get(f"{ROOT}/datasets").json())
        base = f"{ROOT}/datasets/{COWRIE_DATASET_ID}/events"
        response = client.get(base, params={"limit": 4, "username": "student"})
        assert response.status_code == 400
        response = client.get(base, params={"page_size": 4, "username": "student"})
        assert response.status_code == 200
        rows = response.json()["items"]
        assert len(rows) == 1
        assert all(row["dataset_id"] == str(COWRIE_DATASET_ID) for row in rows)
        assert [row["occurred_at"] for row in rows] == sorted(
            (row["occurred_at"] for row in rows), reverse=True,
        )
        assert client.get(base, params={"limit": 101}).status_code == 422
        detail = client.get(f"{base}/{event_id}").json()
        assert detail["source_ip"] == "192.0.2.21"
        assert detail["simulated_success"] is True
        assert "discard-this" not in str(detail)
        assert client.get(f"{base}/{isolated_event_id}").status_code == 404
    finally:
        with engine().begin() as connection:
            connection.execute(delete(Event).where(Event.dataset_id == COWRIE_DATASET_ID, Event.session_key == session_key))
            connection.execute(delete(Dataset).where(Dataset.id == other_dataset))
            assert connection.scalar(select(func.count()).select_from(Event).where(Event.dataset_id == other_dataset)) == 0
