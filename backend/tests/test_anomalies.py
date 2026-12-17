from datetime import datetime, timedelta, timezone
from math import log1p
import random
from threading import Event as ThreadEvent
from time import monotonic, sleep
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError

from backend.app.auth import signer
from backend.app.config import COOKIE
from backend.app.dataset_sources import SYNTHETIC_DATASET_ID
from backend.app.db import engine
from backend.app.main import app
from backend.app.models import Dataset, Event, SessionBehaviorLabel
from backend.app.seed import BEHAVIOR_DEMO_ANOMALIES, BEHAVIOR_DEMO_SESSIONS, seed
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
    training = [ordinary(baseline_random, index) for index in range(50)]
    for index in range(50, 60):
        start = BASE + timedelta(days=index)
        training.append(anomalies.SessionBehavior(
            f"known-burst-{index}", start, start + timedelta(milliseconds=60),
            60 + index % 7, 0,
        ))
    held_out = [ordinary(heldout_random, index) for index in range(60, 70)]
    for index in range(70, 75):
        start = BASE + timedelta(days=index)
        held_out.append(anomalies.SessionBehavior(
            f"burst-{index}", start, start + timedelta(milliseconds=60), 60 + index % 7, 0,
        ))
    return training + held_out


def independent_labels():
    return {
        f"ordinary-{index}": "not_anomalous" for index in range(50)
    } | {
        f"known-burst-{index}": "anomalous" for index in range(50, 60)
    }


def test_supervised_classifier_uses_labeled_sessions_and_detects_millisecond_bursts():
    sessions = independent_sessions()
    labels = independent_labels()
    result = anomalies.assess_sessions(sessions, labels, BASE)
    assert result == anomalies.assess_sessions(list(reversed(sessions)), labels, BASE)
    assert (result.status, result.training_sessions, result.scored_sessions) == ("ready", 60, 15)
    assert (result.training_anomalous_sessions, result.training_non_anomalous_sessions) == (10, 50)
    assert result.model_version == "session-rf-v1"
    predicted = {item.session_key: item.prediction for item in result.items}
    expected = {session.session_key for session in sessions if session.session_key.startswith("burst-")}
    assert {key for key, label in predicted.items() if label == "anomalous"} == expected
    assert not (set(predicted) & set(labels))
    dedicated = next(row for row in sessions if row.session_key == "burst-74")
    assert dedicated.failed_attempts == 64
    assert dedicated.features.duration_seconds == 0.06
    assert round(dedicated.features.attempts_per_minute) == 64_000
    assert predicted[dedicated.session_key] == "anomalous"


def test_seed_supports_analysis_and_reruns_without_duplicate_sessions():
    now = datetime.now(timezone.utc)
    first = anomalies.load_sessions(SYNTHETIC_DATASET_ID, now)
    seed()
    assert anomalies.load_sessions(SYNTHETIC_DATASET_ID, now) == first
    assert len(first) == 15 + BEHAVIOR_DEMO_SESSIONS
    labels = anomalies.load_labels(SYNTHETIC_DATASET_ID)
    assert len(labels) == BEHAVIOR_DEMO_SESSIONS
    assert sum(value == "anomalous" for value in labels.values()) == BEHAVIOR_DEMO_ANOMALIES
    assert set(labels.values()) == {"anomalous", "not_anomalous"}
    result = anomalies.assess_sessions(first, labels, now)
    assert (result.status, result.training_sessions, result.scored_sessions) == ("ready", 65, 15)
    assert (result.training_anomalous_sessions, result.training_non_anomalous_sessions) == (10, 55)
    expected = {f"behavior-demo-{index:02d}" for index in range(BEHAVIOR_DEMO_SESSIONS - BEHAVIOR_DEMO_ANOMALIES, BEHAVIOR_DEMO_SESSIONS)}
    assert not (expected & {item.session_key for item in result.items})


def test_rejects_insufficient_and_unknown_labels():
    sessions = independent_sessions()
    assert anomalies.assess_sessions(sessions, {}, BASE).status == "insufficient_data"
    too_few = {f"ordinary-{index}": "not_anomalous" for index in range(30)}
    assert anomalies.assess_sessions(sessions, too_few, BASE).status == "insufficient_data"
    try:
        anomalies.assess_sessions(sessions, {"ordinary-0": "mystery"}, BASE)
    except ValueError as error:
        assert "Unknown session labels" in str(error)
    else:
        raise AssertionError("Unknown labels must not enter supervised training")


def test_millisecond_attempt_rate_matches_observed_span_and_preserves_old_baseline():
    started = BASE
    session = anomalies.SessionBehavior(
        "sixty-six-in-sixty-ms", started, started + timedelta(milliseconds=60), 66, 0,
    )
    assert session.features.attempts_per_minute == pytest.approx(66_000)
    assert session.vector()[3] == pytest.approx(log1p(66_000))
    assert session.isolation_forest_vector()[3] == pytest.approx(log1p(3_960))


def test_isolation_forest_cutoff_can_treat_repeated_bursts_as_normal():
    generator = random.Random(901)
    training = [
        anomalies.SessionBehavior(
            f"ordinary-{index}", BASE + timedelta(days=index),
            BASE + timedelta(days=index, seconds=generator.randint(18, 90)),
            generator.randint(1, 5), generator.randint(1, 3),
        )
        for index in range(60)
    ]
    training.extend(
        anomalies.SessionBehavior(
            f"known-burst-{index}", BASE + timedelta(days=100 + index),
            BASE + timedelta(days=100 + index, milliseconds=60), 60 + index, 0,
        )
        for index in range(10)
    )
    target_start = BASE + timedelta(days=120)
    target = anomalies.SessionBehavior(
        "target-burst", target_start, target_start + timedelta(milliseconds=60), 66, 0,
    )

    baseline = anomalies.fit_baseline(training)
    assert baseline is not None
    assert anomalies.score_sessions(baseline, [target])[0].score <= 0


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


def test_session_labels_are_dataset_scoped_validated_and_updatable(monkeypatch):
    identities = [uuid4(), uuid4()]
    origin = "http://localhost:8000"
    monkeypatch.setenv("DEMO_USERNAME", "operator")
    monkeypatch.setenv("SESSION_SIGNING_KEY", "synthetic-label-tests")
    monkeypatch.setenv("ALLOWED_ORIGINS", origin)
    rows = []
    for dataset_id in identities:
        event_id = uuid4()
        rows.append(dict(
            id=event_id, dataset_id=dataset_id, session_key="shared-session",
            fingerprint=event_id.hex * 2, occurred_at=BASE,
            event_type="cowrie.login.failed", simulated_success=False,
        ))
    with engine().begin() as connection:
        connection.execute(Dataset.__table__.insert(), [
            {"id": dataset_id, "name": "Label test", "source_type": "synthetic"}
            for dataset_id in identities
        ])
        connection.execute(Event.__table__.insert(), rows)

    url, other = (f"/api/v1/datasets/{dataset_id}/anomalies/labels" for dataset_id in identities)
    try:
        with TestClient(app, base_url=origin) as client:
            client.cookies.set(COOKIE, signer().dumps("operator"))
            assert client.get(url).json() == []
            headers = {"origin": origin}
            labelled = client.put(
                url, headers=headers,
                json={"session_key": "shared-session", "label": "anomalous"},
            )
            assert labelled.status_code == 200
            assert labelled.json()["label_source"] == "operator"
            updated = client.put(
                url, headers=headers,
                json={"session_key": "shared-session", "label": "not_anomalous"},
            )
            assert updated.status_code == 200
            assert updated.json()["label"] == "not_anomalous"
            assert len(client.get(url).json()) == 1
            assert client.get(other).json() == []
            assert client.put(
                url, headers=headers,
                json={"session_key": "shared-session", "label": "mystery"},
            ).status_code == 422
            assert client.put(
                url, headers=headers,
                json={"session_key": "unknown", "label": "unlabeled"},
            ).status_code == 404
            unlabeled = client.put(
                url, headers=headers,
                json={"session_key": "shared-session", "label": "unlabeled"},
            )
            assert unlabeled.status_code == 200
            assert unlabeled.json()["label"] == "unlabeled"

        with pytest.raises(IntegrityError):
            with engine().begin() as connection:
                connection.execute(SessionBehaviorLabel.__table__.insert(), {
                    "dataset_id": identities[0], "session_key": "shared-session",
                    "label": "unknown", "label_source": "operator",
                })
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
    monkeypatch.setattr(anomalies, "load_labels", lambda _: independent_labels())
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
            assert data["training_anomalous_sessions"] == 10
            assert data["training_non_anomalous_sessions"] == 50
            assert data["anomaly_count"] == 5
            assert data["non_anomaly_count"] == 10
            assert {item["prediction"] for item in data["items"]} == {"anomalous", "not_anomalous"}
            assert client.get(url).json() == data
            assert calls == [identities[0]]
    finally:
        release.set()
        with engine().begin() as connection:
            connection.execute(delete(Dataset).where(Dataset.id.in_(identities)))
