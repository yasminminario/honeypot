from datetime import datetime, timedelta, timezone
import random
from threading import Event as ThreadEvent
from time import monotonic, sleep
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete

from backend.app.auth import signer
from backend.app.config import COOKIE
from backend.app.dataset_sources import SYNTHETIC_DATASET_ID
from backend.app.db import engine
from backend.app.main import app
from backend.app.models import Dataset, Event
from backend.app.seed import BEHAVIOR_DEMO_SESSIONS, seed
from backend.app.services import anomalies

BASE = datetime(2026, 1, 1, 9, tzinfo=timezone.utc)


def independent_sessions():
    def ordinary(generator, index):
        start = BASE + timedelta(days=index)
        return anomalies.SessionBehavior(
            f"ordinary-{index}", start, start + timedelta(seconds=generator.randint(18, 90)),
            generator.randint(1, 5), generator.randint(1, 3),
        )

    baseline_random = random.Random(901)
    heldout_random = random.Random(418)
    training = [ordinary(baseline_random, index) for index in range(60)]
    held_out = [ordinary(heldout_random, index) for index in range(60, 70)]
    for index in range(70, 75):
        start = BASE + timedelta(days=index)
        held_out.append(anomalies.SessionBehavior(
            f"burst-{index}", start, start + timedelta(seconds=2), 80 + index, 0,
        ))
    return training + held_out


def test_isolation_forest_evaluates_independent_labeled_holdout():
    sessions = independent_sessions()
    result = anomalies.assess_sessions(sessions, BASE)
    assert result == anomalies.assess_sessions(list(reversed(sessions)), BASE)
    assert (result.status, result.training_sessions, result.scored_sessions) == ("ready", 60, 15)
    flagged = {item.session_key for item in result.items}
    expected = {session.session_key for session in sessions if session.session_key.startswith("burst-")}
    true_positives = len(expected & flagged)
    false_positives = len(flagged - expected)
    print(f"Synthetic holdout: {true_positives}/5 unusual bursts, {false_positives}/10 ordinary sessions flagged")
    assert true_positives == 5
    assert false_positives <= 3
    assert all(item.score > 0 for item in result.items)
    assert not any(session.session_key in flagged for session in sessions[:60])


def test_seed_supports_analysis_and_reruns_without_duplicate_sessions():
    now = datetime.now(timezone.utc)
    first = anomalies.load_sessions(SYNTHETIC_DATASET_ID, now)
    seed()
    assert anomalies.load_sessions(SYNTHETIC_DATASET_ID, now) == first
    assert len(first) == 15 + BEHAVIOR_DEMO_SESSIONS
    result = anomalies.assess_sessions(first, now)
    assert (result.status, result.training_sessions, result.scored_sessions) == ("ready", 64, 16)
    expected = {f"behavior-demo-{index:02d}" for index in range(BEHAVIOR_DEMO_SESSIONS - 5, BEHAVIOR_DEMO_SESSIONS)}
    assert expected <= {item.session_key for item in result.items}


def test_rejects_small_constant_and_overlapping_baselines():
    sessions = independent_sessions()
    assert anomalies.assess_sessions(sessions[:15], BASE).status == "insufficient_data"
    constant = [
        anomalies.SessionBehavior(str(day), BASE + timedelta(days=day), BASE + timedelta(days=day), 1, 0)
        for day in range(40)
    ]
    assert anomalies.assess_sessions(constant, BASE).status == "insufficient_data"
    overlapping = [
        anomalies.SessionBehavior(row.session_key, BASE, row.ended_at, row.failed_attempts, row.simulated_successes)
        for row in sessions
    ]
    assert anomalies.assess_sessions(overlapping, BASE).training_sessions == 0


def test_session_aggregation_isolated_and_requires_quiet_period():
    identities = [uuid4(), uuid4()]
    now = BASE + timedelta(hours=2)
    rows = []
    for dataset_id, session_key, occurred_at in [
        (identities[0], "shared", BASE),
        (identities[0], "active", now - timedelta(minutes=5)),
        (identities[1], "shared", BASE),
        (identities[1], "shared", BASE + timedelta(seconds=15)),
    ]:
        event_id = uuid4()
        rows.append(dict(
            id=event_id, dataset_id=dataset_id, session_key=session_key, fingerprint=event_id.hex * 2,
            occurred_at=occurred_at, event_type="cowrie.login.failed", simulated_success=False,
        ))
    with engine().begin() as connection:
        connection.execute(Dataset.__table__.insert(), [
            {"id": dataset_id, "name": "Test", "source_type": source}
            for dataset_id, source in zip(identities, ("synthetic", "cowrie"), strict=True)
        ])
        connection.execute(Event.__table__.insert(), rows)
    try:
        assert [(row.session_key, row.failed_attempts) for row in anomalies.load_sessions(identities[0], now)] == [("shared", 1)]
        assert [(row.session_key, row.failed_attempts) for row in anomalies.load_sessions(identities[1], now)] == [("shared", 2)]
    finally:
        with engine().begin() as connection:
            connection.execute(delete(Dataset).where(Dataset.id.in_(identities)))


def test_analysis_api_authorizes_background_job_and_keeps_other_dataset_idle(monkeypatch):
    identities = [uuid4(), uuid4()]
    origin = "http://localhost:8000"
    monkeypatch.setenv("DEMO_USERNAME", "operator")
    monkeypatch.setenv("SESSION_SIGNING_KEY", "synthetic-analysis-tests")
    monkeypatch.setenv("ALLOWED_ORIGINS", origin)
    release = ThreadEvent()
    calls = []

    def load(dataset_id, _):
        calls.append(dataset_id)
        if not release.wait(5):
            raise RuntimeError("Test did not release its background job")
        return independent_sessions()

    monkeypatch.setattr(anomalies, "load_sessions", load)
    with engine().begin() as connection:
        connection.execute(Dataset.__table__.insert(), [
            {"id": dataset_id, "name": "Test analysis", "source_type": "synthetic"}
            for dataset_id in identities
        ])
    url, other = (f"/api/v1/datasets/{dataset_id}/anomalies" for dataset_id in identities)
    try:
        with TestClient(app, base_url=origin) as client:
            assert client.get(url).status_code == 401
            client.cookies.set(COOKIE, signer().dumps("operator"))
            assert client.get(url).json()["status"] == "not_trained"
            assert client.post(f"{url}/train").status_code == 403
            headers = {"origin": origin}
            assert client.post(f"{url}/train", headers=headers).status_code == 202
            assert client.get(url).json()["status"] == "training"
            assert client.post(f"{other}/train", headers=headers).status_code == 409
            assert client.get(other).json()["status"] == "not_trained"
            release.set()
            deadline = monotonic() + 10
            while (data := client.get(url).json())["status"] == "training" and monotonic() < deadline:
                sleep(.02)
            assert data["status"] == "ready" and data["items"]
            assert client.get(url).json() == data
            assert calls == [identities[0]]
    finally:
        release.set()
        with engine().begin() as connection:
            connection.execute(delete(Dataset).where(Dataset.id.in_(identities)))
