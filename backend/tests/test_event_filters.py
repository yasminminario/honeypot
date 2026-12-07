from datetime import datetime
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete

from backend.app.auth import signer
from backend.app.config import COOKIE
from backend.app.db import engine
from backend.app.main import app
from backend.app.models import Dataset, Event

ROOT = "/api/v1/datasets"
FAILED = "cowrie.login.failed"
SUCCESS = "cowrie.login.success"
CONNECTED = "cowrie.session.connect"
START = "2026-01-01T10:00:00Z"
TIE = "2026-01-01T11:00:00Z"
END = "2026-01-01T12:00:00Z"


@pytest.fixture
def datasets():
    main, other, empty = uuid4(), uuid4(), uuid4()
    ids = [uuid4() for _ in range(5)]
    ids[1:3] = sorted(ids[1:3])
    samples = [
        (main, ids[0], START, FAILED, "192.0.2.10", "student", False),
        (main, ids[1], TIE, FAILED, "192.0.2.10", "student", False),
        (main, ids[2], TIE, SUCCESS, "2001:db8::10", "Student", True),
        (main, ids[3], END, CONNECTED, None, None, None),
        (other, ids[4], TIE, FAILED, "192.0.2.10", "student", False),
    ]
    dataset_ids = [main, other, empty]
    try:
        with engine().begin() as db:
            db.execute(Dataset.__table__.insert(), [
                {"id": dataset_id, "name": label, "source_type": "simulated"}
                for dataset_id, label in zip(dataset_ids, ["Filters", "Overlap", "Empty"])
            ])
            db.execute(Event.__table__.insert(), [
                dict(
                    id=event_id, dataset_id=dataset_id, fingerprint=event_id.hex * 2,
                    occurred_at=datetime.fromisoformat(timestamp), event_type=kind, source_ip=ip,
                    username=username, simulated_success=success, session_key="synthetic",
                    details={"password": "discard-this", "raw": "discard-this"},
                )
                for dataset_id, event_id, timestamp, kind, ip, username, success in samples
            ])
        yield main, other, empty, [str(value) for value in ids]
    finally:
        with engine().begin() as db:
            db.execute(delete(Dataset).where(Dataset.id.in_(dataset_ids)))


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("DEMO_USERNAME", "operator")
    monkeypatch.setenv("SESSION_SIGNING_KEY", "synthetic-event-filter-test-key")
    with TestClient(app) as client:
        client.cookies.set(COOKIE, signer().dumps("operator"))
        yield client


def fetch(client, dataset_id, **params):
    response = client.get(f"{ROOT}/{dataset_id}/events", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def item_ids(result):
    return [event["id"] for event in result["items"]]


def test_default_and_safe_fields(client, datasets):
    main, _, _, ids = datasets
    result = fetch(client, main)
    assert item_ids(result) == ids[3::-1]
    assert {k: v for k, v in result.items() if k != "items"} == {
        "page": 1, "page_size": 25, "total": 4, "total_pages": 1,
    }
    assert set(result["items"][0]) == {
        "id", "dataset_id", "session_key", "occurred_at", "event_type",
        "source_ip", "username", "simulated_success",
    }
    assert "discard-this" not in str(result)


@pytest.mark.parametrize(("params", "expected"), [
    ({"from": TIE}, [1, 2, 3]),
    ({"to": TIE}, [0, 1, 2]),
    ({"event_type": FAILED}, [0, 1]),
    ({"source_ip": "192.0.2.10"}, [0, 1]),
    ({"source_ip": "2001:0db8:0:0:0:0:0:0010"}, [2]),
    ({"username": "student"}, [0, 1]),
    ({"username": "Student"}, [2]),
    ({"simulated_success": "true"}, [2]),
    ({"simulated_success": "false"}, [0, 1]),
    ({"from": "2026-01-01T13:00:00+02:00", "to": "2026-01-01T06:00:00-05:00"}, [1, 2]),
])
def test_each_filter(client, datasets, params, expected):
    main, _, _, ids = datasets
    result = fetch(client, main, order="asc", **params)
    assert item_ids(result) == [ids[index] for index in expected]
    assert result["total"] == len(expected)


def test_combined_filters_and_dataset_isolation(client, datasets):
    main, other, _, ids = datasets
    params = {
        "from": TIE, "to": TIE, "event_type": FAILED, "source_ip": "192.0.2.10",
        "username": "student", "simulated_success": "false",
    }
    for dataset_id, event_id in ((main, ids[1]), (other, ids[4])):
        result = fetch(client, dataset_id, **params)
        assert item_ids(result) == [event_id]
        assert result["total"] == 1
        assert result["items"][0]["dataset_id"] == str(dataset_id)
    assert client.get(f"{ROOT}/{main}/events/{ids[4]}").status_code == 404


@pytest.mark.parametrize("order", ["asc", "desc"])
def test_sorting_before_pagination_with_ties(client, datasets, order):
    main, _, _, ids = datasets
    expected = ids[:4] if order == "asc" else ids[3::-1]
    for page in range(1, 6):
        result = fetch(client, main, order=order, page=page, page_size=1)
        assert item_ids(result) == expected[page - 1:page]
        assert (result["page"], result["page_size"], result["total"], result["total_pages"]) == (page, 1, 4, 4)


def test_empty_results_and_missing_dataset(client, datasets):
    main, _, empty, _ = datasets
    expected = {"items": [], "page": 3, "page_size": 100, "total": 0, "total_pages": 0}
    assert fetch(client, main, username="missing", page=3, page_size=100) == expected
    assert fetch(client, empty, page=3, page_size=100) == expected
    assert client.get(f"{ROOT}/{uuid4()}/events").status_code == 404


@pytest.mark.parametrize(("params", "status"), [
    ({"from": "bad-date"}, 422),
    ({"to": "2026-01-01T12:00:00"}, 422),
    ({"from": "1767261600"}, 422),
    ({"from": END, "to": START}, 400),
    ({"source_ip": "300.0.0.1"}, 422),
    ({"source_ip": "192.0.2.10/24"}, 422),
    ({"source_ip": "fe80::1%eth0"}, 400),
    ({"simulated_success": "maybe"}, 422),
    ({"order": "newest"}, 422),
    ({"page": 0}, 422),
    ({"page": "1.5"}, 422),
    ({"page_size": 0}, 422),
    ({"page_size": 101}, 422),
    ({"limit": 1, "order": "asc"}, 400),
])
def test_invalid_parameters(client, datasets, params, status):
    main, _, _, _ = datasets
    assert client.get(f"{ROOT}/{main}/events", params=params).status_code == status


def test_anonymous_requests_are_denied(client, datasets):
    main, _, _, _ = datasets
    client.cookies.clear()
    response = client.get(f"{ROOT}/{main}/events", params={"page": 2})
    assert response.status_code == 401


def test_legacy_limit_returns_array(client, datasets):
    main, _, _, ids = datasets
    assert [item["id"] for item in fetch(client, main, limit=2)] == ids[3:1:-1]
