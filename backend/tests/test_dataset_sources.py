import json
from threading import Event as StopEvent
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete, select, update

from backend.app.auth import signer
from backend.app.config import COOKIE
from backend.app.dataset_sources import (
    COWRIE_DATASET_ID, LEGACY_DATASET_ID, SYNTHETIC_DATASET_ID, require_dataset_source,
)
from backend.app.db import engine
from backend.app.main import app
from backend.app.models import Dataset, Event
from backend.app.seed import seed
from collector.app.normalize import normalize
from collector.app.worker import follow


class StopAtEndOfLog(StopEvent):
    def wait(self, timeout=None):
        self.set()
        return True


def cowrie_line(session, offset=0):
    return (json.dumps({
        "eventid": "cowrie.login.failed",
        "timestamp": f"2026-04-04T10:00:{offset:02d}Z",
        "session": session,
        "src_ip": "192.0.2.45",
        "username": "student",
        "password": "discard-this",
        "dataset_id": str(SYNTHETIC_DATASET_ID),
        "source_type": "synthetic",
    }) + "\n").encode()


def test_legacy_seed_identity_and_collector_replay(tmp_path):
    session = f"routing-{uuid4()}"
    legacy_line = cowrie_line(session)
    live_line = cowrie_line(session, 1)
    assert "dataset_id" not in normalize(live_line)
    assert "source_type" not in normalize(live_line)
    old_event_id = uuid4()
    with engine().begin() as connection:
        # A plain insert prevents this fixture from overwriting a real legacy dataset.
        connection.execute(Dataset.__table__.insert(), {
            "id": LEGACY_DATASET_ID, "name": "SSH Authentication Lab", "source_type": "simulated",
        })
        synthetic_id = connection.scalar(select(Event.id).where(
            Event.dataset_id == SYNTHETIC_DATASET_ID,
        ).limit(1))
        connection.execute(update(Event).where(Event.id == synthetic_id).values(dataset_id=LEGACY_DATASET_ID))
        connection.execute(Event.__table__.insert(), {
            "id": old_event_id, "dataset_id": LEGACY_DATASET_ID, **normalize(legacy_line),
        })

    try:
        seed()
        seed()
        path = tmp_path / "cowrie.json"
        path.write_bytes(legacy_line + live_line + live_line)
        follow(path, StopAtEndOfLog())
        follow(path, StopAtEndOfLog())

        with engine().connect() as connection:
            assert connection.scalar(select(Event.dataset_id).where(Event.id == synthetic_id)) == SYNTHETIC_DATASET_ID
            assert connection.scalar(select(Dataset.source_type).where(Dataset.id == LEGACY_DATASET_ID)) == "legacy"
            rows = connection.execute(select(Event.id, Event.dataset_id, Event.details).where(
                Event.session_key == session,
            )).all()
            assert len(rows) == 2
            assert {row.dataset_id for row in rows} == {LEGACY_DATASET_ID, COWRIE_DATASET_ID}
            assert any(row.id == old_event_id and row.dataset_id == LEGACY_DATASET_ID for row in rows)
            assert all(row.details == {} for row in rows)
    finally:
        with engine().begin() as connection:
            connection.execute(delete(Event).where(Event.session_key == session))
            connection.execute(delete(Dataset).where(Dataset.id == LEGACY_DATASET_ID))


def test_requires_expected_dataset_source():
    with engine().connect() as connection:
        for invalid_id in (uuid4(), SYNTHETIC_DATASET_ID):
            with pytest.raises(RuntimeError, match="Run migrations and the CyberBee seed"):
                require_dataset_source(connection, invalid_id, "cowrie")


def test_dataset_api_exposes_provenance_and_scopes_investigation(monkeypatch, tmp_path):
    session = "synthetic-00"
    # A shared session key and source IP must not merge evidence across sources.
    path = tmp_path / "cowrie.json"
    payload = json.loads(cowrie_line(session))
    payload["src_ip"] = "192.0.2.1"
    path.write_bytes(b"".join(
        (json.dumps({**payload, "timestamp": f"2026-01-01T00:00:{offset:02d}Z"}) + "\n").encode()
        for offset in range(5)
    ))
    fingerprints = [normalize(line)["fingerprint"] for line in path.read_bytes().splitlines()]
    monkeypatch.setenv("DEMO_USERNAME", "operator")
    monkeypatch.setenv("SESSION_SIGNING_KEY", "synthetic-source-routing-test")
    try:
        follow(path, StopAtEndOfLog())
        with TestClient(app) as client:
            client.cookies.set(COOKIE, signer().dumps("operator"))
            response = client.get("/api/v1/datasets")
            assert response.status_code == 200
            datasets = {row["id"]: row for row in response.json()}
            for identity, category, name, count in (
                (SYNTHETIC_DATASET_ID, "synthetic", "Synthetic Demo Data", 8),
                (COWRIE_DATASET_ID, "cowrie", "Cowrie Captured Events", 5),
            ):
                dataset = datasets[str(identity)]
                assert (dataset["source_type"], dataset["name"]) == (category, name)
                assert dataset["description"] and dataset["created_at"]
                base = f"/api/v1/datasets/{identity}"
                response = client.get(f"{base}/sessions/{session}")
                assert response.status_code == 200
                assert response.json()["event_count"] == count
                assert {row["dataset_id"] for row in response.json()["events"]} == {str(identity)}
                response = client.get(f"{base}/findings", params={"source_ip": "192.0.2.1"})
                assert response.status_code == 200
                scoped_ids = {row["id"] for row in client.get(
                    f"{base}/events", params={"source_ip": "192.0.2.1", "page_size": 100},
                ).json()["items"]}
                evidence = {event_id for row in response.json()["items"] for event_id in row["evidence_event_ids"]}
                assert evidence and evidence <= scoped_ids
    finally:
        with engine().begin() as connection:
            connection.execute(delete(Event).where(
                Event.dataset_id == COWRIE_DATASET_ID, Event.fingerprint.in_(fingerprints),
            ))
