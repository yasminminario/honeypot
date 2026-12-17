from datetime import datetime, timedelta, timezone
import json
from urllib.parse import quote
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete

from backend.app.auth import signer
from backend.app.config import COOKIE
from backend.app.dataset_sources import COWRIE_DATASET_ID, SYNTHETIC_DATASET_ID
from backend.app.db import engine
from backend.app.main import app
from backend.app.models import Dataset, Event
from collector.app.normalize import normalize
from collector.app.worker import persist

ROOT = "/api/v1/datasets"
FAILED = "cowrie.login.failed"
SUCCESS = "cowrie.login.success"
CONNECTED = "cowrie.session.connect"
BASE_TIME = datetime(2026, 3, 1, 10, 0, 0, tzinfo=timezone.utc)


def test_cowrie_lifecycle_ingestion_deduplicates_and_preserves_sessions(client):
    keys = [uuid4().hex, uuid4().hex]
    root = f"{ROOT}/{COWRIE_DATASET_ID}/sessions"
    try:
        for key in keys:
            for offset, event_type in enumerate((CONNECTED, FAILED, SUCCESS, "cowrie.session.closed")):
                record = normalize(json.dumps({
                    "eventid": event_type, "session": key, "src_ip": "192.0.2.10",
                    "timestamp": (BASE_TIME + timedelta(seconds=offset)).isoformat(),
                    "username": "student",
                }).encode())
                persist(record)
                persist(record)
        for key in keys:
            response = client.get(f"{root}/{key}")
            assert response.status_code == 200
            events = response.json()["events"]
            assert [event["event_type"] for event in events] == [CONNECTED, FAILED, SUCCESS, "cowrie.session.closed"]
            assert [event["simulated_success"] for event in events] == [None, False, True, None]
            assert {event["session_key"] for event in events} == {key}
    finally:
        with engine().begin() as connection:
            connection.execute(delete(Event).where(Event.dataset_id == COWRIE_DATASET_ID, Event.session_key.in_(keys)))


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("DEMO_USERNAME", "operator")
    monkeypatch.setenv("SESSION_SIGNING_KEY", "synthetic-sessions-test-key")
    with TestClient(app) as test_client:
        test_client.cookies.set(COOKIE, signer().dumps("operator"))
        yield test_client


@pytest.fixture
def session_datasets():
    main_id, other_id, empty_id = uuid4(), uuid4(), uuid4()
    tied_ids = sorted([uuid4(), uuid4()])
    rows = []
    main_event_ids: dict[str, list[str]] = {
        "sess-alpha": [],
        "sess-beta": [],
        "sess-tie-a": [],
        "sess-tie-b": [],
        "sess-null-ip": [],
    }
    other_event_ids: list[str] = []

    def add_event(
        dataset_id,
        session_key,
        offset_seconds,
        event_type,
        source_ip,
        username,
        simulated_success,
        *,
        event_id=None,
        tz=timezone.utc,
    ):
        eid = event_id or uuid4()
        rows.append(
            dict(
                id=eid,
                dataset_id=dataset_id,
                fingerprint=eid.hex * 2,
                session_key=session_key,
                occurred_at=(BASE_TIME + timedelta(seconds=offset_seconds)).astimezone(tz),
                event_type=event_type,
                source_ip=source_ip,
                username=username,
                simulated_success=simulated_success,
                details={"password": "discard-this", "raw": "private-data"},
            )
        )
        return str(eid)

    # sess-alpha: mixed tz offsets, connect + 2 failures + 1 simulated success, partial null source_ip
    main_event_ids["sess-alpha"].append(
        add_event(main_id, "sess-alpha", 0, CONNECTED, None, None, None)
    )
    main_event_ids["sess-alpha"].append(
        add_event(
            main_id,
            "sess-alpha",
            10,
            FAILED,
            "192.0.2.10",
            "student",
            False,
            tz=timezone(timedelta(hours=2)),
        )
    )
    # Same timestamp (offset=20) with deterministic UUID ordering (tied_ids[0] < tied_ids[1])
    main_event_ids["sess-alpha"].append(
        add_event(
            main_id,
            "sess-alpha",
            20,
            FAILED,
            "192.0.2.10",
            "admin",
            False,
            event_id=tied_ids[1],
        )
    )
    main_event_ids["sess-alpha"].append(
        add_event(
            main_id,
            "sess-alpha",
            20,
            SUCCESS,
            "192.0.2.10",
            "student",
            True,
            event_id=tied_ids[0],
            tz=timezone(timedelta(hours=-5)),
        )
    )

    # sess-beta: IPv6 source IP, ends later than sess-alpha
    main_event_ids["sess-beta"].append(
        add_event(main_id, "sess-beta", 30, CONNECTED, "2001:0db8::10", None, None)
    )
    main_event_ids["sess-beta"].append(
        add_event(main_id, "sess-beta", 50, FAILED, "2001:db8::10", "labuser", False)
    )

    # sess-tie-a & sess-tie-b: identical start/end timestamps to verify deterministic key tie-breaker
    main_event_ids["sess-tie-a"].append(
        add_event(main_id, "sess-tie-a", 40, FAILED, "198.51.100.1", "u1", False)
    )
    main_event_ids["sess-tie-b"].append(
        add_event(main_id, "sess-tie-b", 40, FAILED, "198.51.100.2", "u2", False)
    )

    # sess-null-ip: every event missing source_ip, newest end timestamp
    main_event_ids["sess-null-ip"].append(
        add_event(main_id, "sess-null-ip", 60, CONNECTED, None, None, None)
    )

    # Identical session_key ("sess-alpha") and unique key ("other-only") in other_id
    other_event_ids.append(
        add_event(other_id, "sess-alpha", 100, FAILED, "203.0.113.5", "other-user", False)
    )
    other_event_ids.append(
        add_event(other_id, "other-only", 110, SUCCESS, "203.0.113.6", "other-user", True)
    )

    try:
        with engine().begin() as db:
            db.execute(
                Dataset.__table__.insert(),
                [
                    {"id": main_id, "name": "Sessions Main", "source_type": "synthetic"},
                    {"id": other_id, "name": "Sessions Other", "source_type": "synthetic"},
                    {"id": empty_id, "name": "Sessions Empty", "source_type": "synthetic"},
                ],
            )
            db.execute(Event.__table__.insert(), rows)
        yield main_id, other_id, empty_id, main_event_ids, tied_ids, other_event_ids
    finally:
        with engine().begin() as db:
            db.execute(delete(Dataset).where(Dataset.id.in_([main_id, other_id, empty_id])))


def test_authentication_and_missing_dataset(client, session_datasets):
    main_id, _, empty_id, _, _, _ = session_datasets
    missing_dataset = uuid4()

    assert client.get(f"{ROOT}/{missing_dataset}/sessions").status_code == 404
    assert client.get(f"{ROOT}/{missing_dataset}/sessions/sess-alpha").status_code == 404

    empty_resp = client.get(f"{ROOT}/{empty_id}/sessions")
    assert empty_resp.status_code == 200
    assert empty_resp.json() == {
        "items": [],
        "page": 1,
        "page_size": 25,
        "total": 0,
        "total_pages": 0,
    }
    assert client.get(f"{ROOT}/{empty_id}/sessions/sess-alpha").status_code == 404

    client.cookies.clear()
    assert client.get(f"{ROOT}/{main_id}/sessions").status_code == 401
    assert client.get(f"{ROOT}/{main_id}/sessions/sess-alpha").status_code == 401


def test_session_list_aggregation_safe_fields_and_null_source_ip(client, session_datasets):
    main_id, _, _, _, _, _ = session_datasets
    response = client.get(f"{ROOT}/{main_id}/sessions")
    assert response.status_code == 200, response.text
    payload = response.json()

    assert "discard-this" not in response.text
    assert "private-data" not in response.text
    assert payload["page"] == 1
    assert payload["page_size"] == 25
    assert payload["total"] == 5
    assert payload["total_pages"] == 1

    # Default timeline order is newest ended_at first, deterministic tie-breaker on session_key.
    keys = [item["session_key"] for item in payload["items"]]
    assert keys == ["sess-null-ip", "sess-beta", "sess-tie-b", "sess-tie-a", "sess-alpha"]

    by_key = {item["session_key"]: item for item in payload["items"]}
    alpha = by_key["sess-alpha"]
    assert set(alpha) == {
        "dataset_id",
        "session_key",
        "started_at",
        "ended_at",
        "source_ip",
        "event_count",
        "failed_login_count",
        "successful_login_count",
    }
    assert alpha["dataset_id"] == str(main_id)
    assert alpha["started_at"] == "2026-03-01T10:00:00Z"
    assert alpha["ended_at"] == "2026-03-01T10:00:20Z"
    assert alpha["source_ip"] == "192.0.2.10"
    assert alpha["event_count"] == 4
    assert alpha["failed_login_count"] == 2
    assert alpha["successful_login_count"] == 1

    beta = by_key["sess-beta"]
    assert beta["source_ip"] == "2001:db8::10"
    assert beta["event_count"] == 2
    assert beta["failed_login_count"] == 1
    assert beta["successful_login_count"] == 0

    null_ip = by_key["sess-null-ip"]
    assert null_ip["source_ip"] is None
    assert null_ip["event_count"] == 1
    assert null_ip["failed_login_count"] == 0
    assert null_ip["successful_login_count"] == 0


@pytest.mark.parametrize("order", ["asc", "desc"])
def test_session_list_ordering_and_pagination(client, session_datasets, order):
    main_id, _, _, _, _, _ = session_datasets
    expected = ["sess-alpha", "sess-tie-a", "sess-tie-b", "sess-beta", "sess-null-ip"]
    if order == "desc":
        expected = list(reversed(expected))

    collected = []
    for page in range(1, 5):
        resp = client.get(
            f"{ROOT}/{main_id}/sessions",
            params={"order": order, "page": page, "page_size": 2},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["page"] == page
        assert body["page_size"] == 2
        assert body["total"] == 5
        assert body["total_pages"] == 3
        collected.extend(item["session_key"] for item in body["items"])

    assert collected == expected


@pytest.mark.parametrize(
    "params",
    [
        {"page": 0},
        {"page": "abc"},
        {"page_size": 0},
        {"page_size": 101},
        {"order": "latest"},
    ],
)
def test_session_list_invalid_query_params(client, session_datasets, params):
    main_id, _, _, _, _, _ = session_datasets
    assert client.get(f"{ROOT}/{main_id}/sessions", params=params).status_code == 422


def test_session_detail_deterministic_event_order_and_404(client, session_datasets):
    main_id, _, _, main_event_ids, tied_ids, _ = session_datasets
    resp = client.get(f"{ROOT}/{main_id}/sessions/sess-alpha")
    assert resp.status_code == 200, resp.text
    detail = resp.json()

    assert "discard-this" not in resp.text
    assert "private-data" not in resp.text
    assert detail["dataset_id"] == str(main_id)
    assert detail["session_key"] == "sess-alpha"
    assert detail["started_at"] == "2026-03-01T10:00:00Z"
    assert detail["ended_at"] == "2026-03-01T10:00:20Z"
    assert detail["source_ip"] == "192.0.2.10"
    assert detail["event_count"] == 4
    assert detail["failed_login_count"] == 2
    assert detail["successful_login_count"] == 1

    expected_asc_ids = [
        main_event_ids["sess-alpha"][0],
        main_event_ids["sess-alpha"][1],
        str(tied_ids[0]),
        str(tied_ids[1]),
    ]
    assert [event["id"] for event in detail["events"]] == expected_asc_ids
    assert set(detail["events"][0]) == {
        "id",
        "dataset_id",
        "session_key",
        "occurred_at",
        "event_type",
        "source_ip",
        "username",
        "simulated_success",
    }

    desc_resp = client.get(f"{ROOT}/{main_id}/sessions/sess-alpha", params={"order": "desc"})
    assert desc_resp.status_code == 200
    assert [event["id"] for event in desc_resp.json()["events"]] == list(reversed(expected_asc_ids))

    # Unknown and invalid session keys return 404 rather than 5xx.
    assert client.get(f"{ROOT}/{main_id}/sessions/does-not-exist").status_code == 404
    assert client.get(f"{ROOT}/{main_id}/sessions/{'x' * 129}").status_code == 404
    assert client.get(f"{ROOT}/{main_id}/sessions/{quote('bad\x00key')}").status_code == 404


def test_identical_session_keys_across_datasets_remain_isolated(client, session_datasets):
    main_id, other_id, _, _, _, other_event_ids = session_datasets

    main_resp = client.get(f"{ROOT}/{main_id}/sessions/sess-alpha")
    other_resp = client.get(f"{ROOT}/{other_id}/sessions/sess-alpha")
    assert main_resp.status_code == 200
    assert other_resp.status_code == 200

    main_body = main_resp.json()
    other_body = other_resp.json()
    assert main_body["dataset_id"] == str(main_id)
    assert main_body["event_count"] == 4
    assert main_body["source_ip"] == "192.0.2.10"

    assert other_body["dataset_id"] == str(other_id)
    assert other_body["event_count"] == 1
    assert other_body["failed_login_count"] == 1
    assert other_body["successful_login_count"] == 0
    assert other_body["source_ip"] == "203.0.113.5"
    assert [e["id"] for e in other_body["events"]] == [other_event_ids[0]]
    assert "other-user" not in main_resp.text

    # Session belonging only to other_id must return 404 under main_id.
    assert client.get(f"{ROOT}/{main_id}/sessions/other-only").status_code == 404
    assert client.get(f"{ROOT}/{other_id}/sessions/other-only").status_code == 200


def test_session_detail_opens_listed_key_containing_slash(client, session_datasets):
    main_id, other_id, _, _, _, _ = session_datasets
    event_id = uuid4()
    session_key = "batch/a"
    with engine().begin() as db:
        db.execute(Event.__table__.insert(), {
            "id": event_id,
            "dataset_id": main_id,
            "fingerprint": event_id.hex * 2,
            "session_key": session_key,
            "occurred_at": BASE_TIME,
            "event_type": CONNECTED,
        })

    base = f"{ROOT}/{main_id}/sessions"
    listed = client.get(base)
    assert listed.status_code == 200
    item = next(item for item in listed.json()["items"] if item["session_key"] == session_key)
    encoded_key = quote(item["session_key"], safe="")
    detail = client.get(f"{base}/{encoded_key}")
    assert detail.status_code == 200
    assert detail.json()["session_key"] == session_key
    assert [row["id"] for row in detail.json()["events"]] == [str(event_id)]
    assert client.get(f"{ROOT}/{other_id}/sessions/{encoded_key}").status_code == 404


def test_sessions_run_on_seeded_lab_dataset(client):
    list_resp = client.get(f"{ROOT}/{SYNTHETIC_DATASET_ID}/sessions", params={"page_size": 100})
    assert list_resp.status_code == 200, list_resp.text
    payload = list_resp.json()
    assert payload["total"] == 80
    original_sessions = [item for item in payload["items"] if item["session_key"].startswith("synthetic-")]
    assert len(original_sessions) == 15
    assert sum(item["event_count"] for item in original_sessions) == 120

    detail_resp = client.get(f"{ROOT}/{SYNTHETIC_DATASET_ID}/sessions/synthetic-00")
    assert detail_resp.status_code == 200, detail_resp.text
    detail = detail_resp.json()
    assert detail["session_key"] == "synthetic-00"
    assert detail["event_count"] == 8
    assert detail["failed_login_count"] == 7
    assert detail["successful_login_count"] == 1
    assert [e["occurred_at"] for e in detail["events"]] == sorted(
        e["occurred_at"] for e in detail["events"]
    )
