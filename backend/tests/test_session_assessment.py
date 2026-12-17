from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.orm import Session

from backend.app.auth import signer
from backend.app.config import COOKIE
from backend.app.dataset_sources import COWRIE_DATASET_ID, SYNTHETIC_DATASET_ID
from backend.app.db import engine
from backend.app.main import app
from backend.app.models import Dataset, Event, SessionBehaviorLabel
from backend.app.services import session_assessment as service
from backend.app.services.anomalies import SessionBehavior
from ml.evaluation.evaluate import evaluate
from ml.evaluation.scenarios import chronological_group_split, generate


def test_cache_reuses_only_compatible_history_and_supports_explicit_retraining(monkeypatch):
    models = service.SessionModels()
    dataset, other = uuid4(), uuid4()
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)

    def row(index, *, end=None):
        instant = start + timedelta(days=index)
        return SessionBehavior(str(index), instant, end or instant + timedelta(seconds=index + 1), index + 1, 0)

    calls = []
    labels = {
        str(index): "anomalous" if index % 2 else "not_anomalous"
        for index in range(34)
    }
    original = service.fit_classifier

    def capture_fit(rows, training_labels):
        calls.append((rows, training_labels))
        return original(rows, training_labels)

    monkeypatch.setattr(service, "fit_classifier", capture_fit)
    target = row(35)
    history = [row(i) for i in range(35)] + [target, row(36), row(34, end=target.started_at)]
    first = models.assess(dataset, "cowrie", target, target.started_at, history, labels)
    assert first.status == "ready" and first.training_sessions == 34
    assert all(
        r.ended_at < target.started_at and r.session_key != target.session_key
        for r in calls[0][0]
    )
    assert models.assess(dataset, "cowrie", row(36), row(36).started_at, history, labels).model_reused
    assert len(calls) == 1
    assert not models.assess(
        dataset, "cowrie", target, target.started_at, history, labels, retrain=True,
    ).model_reused
    assert len(calls) == 2
    early = row(4)
    assert models.assess(dataset, "cowrie", early, early.started_at, history, labels).status == "insufficient_data"
    assert models.assess(other, "external", target, target.started_at, [], {}).status == "insufficient_data"


def test_target_label_is_excluded_from_its_own_training():
    models = service.SessionModels()
    dataset = uuid4()
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)

    def row(index):
        instant = start + timedelta(days=index)
        return SessionBehavior(str(index), instant, instant + timedelta(seconds=index + 1), index + 1, 0)

    target = row(35)
    history = [row(index) for index in range(35)]
    labels = {
        str(index): "anomalous" if index % 2 else "not_anomalous"
        for index in range(34)
    }
    labels[target.session_key] = "anomalous"
    assessed = models.assess(dataset, "cowrie", target, target.started_at, history, labels)
    assert assessed.status == "ready"
    assert assessed.training_sessions == 34
    assert assessed.label == "anomalous"
    assert assessed.assessment.prediction in ("anomalous", "not_anomalous")


def test_session_assessment_api_uses_selected_dataset_and_historical_baseline(monkeypatch):
    origin = "http://localhost:8000"
    monkeypatch.setenv("DEMO_USERNAME", "operator")
    monkeypatch.setenv("SESSION_SIGNING_KEY", "session-assessment-test")
    monkeypatch.setenv("ALLOWED_ORIGINS", origin)
    monkeypatch.setattr(service, "session_models", service.SessionModels())
    with TestClient(app, base_url=origin) as client:
        synthetic = f"/api/v1/datasets/{SYNTHETIC_DATASET_ID}/anomalies/session"
        request = dict(params={"session_key": "behavior-demo-64"}, headers={"origin": origin})
        assert client.post(synthetic, **request).status_code == 401
        client.cookies.set(COOKIE, signer().dumps("operator"))
        first = client.post(synthetic, **request)
        assert first.status_code == 200
        assert first.json()["training_sessions"] == 64
        assert first.json()["training_anomalous_sessions"] == 9
        assert first.json()["training_non_anomalous_sessions"] == 55
        assert first.json()["assessment"]["session_key"] == "behavior-demo-64"
        assert first.json()["assessment"]["prediction"] == "anomalous"
        assert first.json()["label"] == "anomalous"
        assert first.json()["status"] == "ready"
        assert client.post(synthetic, **request).json()["model_reused"]
        request["params"]["retrain"] = "true"
        assert not client.post(synthetic, **request).json()["model_reused"]
        request["params"]["session_key"] = "synthetic-00"
        assert client.post(synthetic, **request).json()["status"] == "insufficient_data"
        assert client.post(f"/api/v1/datasets/{COWRIE_DATASET_ID}/anomalies/session", **request).status_code == 404


def test_independent_evaluation_is_reproducible():
    result = evaluate(6219)
    assert result == evaluate(6219)
    assert (
        result["training_samples"], result["validation_samples"], result["test_samples"],
    ) == (180, 60, 60)
    assert result["model_configuration"]["random_state"] == 42
    assert sum(map(sum, result["supervised_random_forest"]["confusion_matrix"])) == 60
    assert sum(map(sum, result["isolation_forest_baseline"]["confusion_matrix"])) == 60
    assert result["supervised_random_forest"]["confusion_matrix"] == [[48, 0], [0, 12]]
    assert result["isolation_forest_baseline"]["confusion_matrix"] == [[43, 5], [8, 4]]
    assert result["rules_f01_f02_f03"]["confusion_matrix"] == [[24, 24], [0, 12]]
    assert result["dedicated_high_rate_case"]["failed_attempts"] == 66
    assert result["dedicated_high_rate_case"]["duration_seconds"] == 0.06
    assert result["dedicated_high_rate_case"]["prediction"] == "anomalous"
    assert result["dedicated_high_rate_case"]["rule_flagged"]
    assert result["by_pattern"]["high_rate_failure_burst"]["rule_flags"] > 0
    assert result["by_pattern"]["short_failure_sequence"]["total"] == 6


def test_evaluation_split_is_chronological_and_group_disjoint():
    training, validation, test = chronological_group_split(generate(6219))
    groups = [
        {row.group_id for row in split}
        for split in (training, validation, test)
    ]
    assert groups[0].isdisjoint(groups[1])
    assert groups[0].isdisjoint(groups[2])
    assert groups[1].isdisjoint(groups[2])
    assert max(row.behavior.started_at for row in training) < min(
        row.behavior.started_at for row in validation
    )
    assert max(row.behavior.started_at for row in validation) < min(
        row.behavior.started_at for row in test
    )


def test_database_cutoff_uses_connection_and_excludes_overlapping_closure():
    dataset_id = uuid4()
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    rows = []

    def add(key, timestamp, kind, outcome):
        rows.append(dict(
            dataset_id=dataset_id, session_key=key, fingerprint=uuid4().hex * 2,
            occurred_at=timestamp, event_type=kind, simulated_success=outcome,
        ))

    label_rows = []
    for day in range(32):
        at = start + timedelta(days=day, seconds=day)
        attempts = 1 + day % 7
        for attempt in range(attempts):
            add(f"history-{day}", at + timedelta(seconds=attempt), "cowrie.login.failed", False)
        label_rows.append({
            "dataset_id": dataset_id, "session_key": f"history-{day}",
            "label": "not_anomalous" if day < 25 else "anomalous",
            "label_source": "operator",
        })
    cutoff = start + timedelta(days=31, hours=1)
    add("history-31", cutoff + timedelta(minutes=1), "cowrie.session.closed", None)
    add("target", cutoff, "cowrie.session.connect", None)
    add("target", cutoff + timedelta(minutes=2), "cowrie.login.failed", False)
    add("connection-only", cutoff + timedelta(minutes=3), "cowrie.session.connect", None)

    with engine().begin() as connection:
        connection.execute(Dataset.__table__.insert(), {"id": dataset_id, "name": "Test", "source_type": "cowrie"})
        connection.execute(Event.__table__.insert(), rows)
        connection.execute(SessionBehaviorLabel.__table__.insert(), label_rows)
    try:
        with Session(engine()) as db:
            result = service.assess_dataset_session(db, dataset_id, "cowrie", "target", retrain=False)
            assert result.training_cutoff == cutoff
            assert result.training_sessions == 31
            assert result.assessment.started_at == cutoff + timedelta(minutes=2)
            no_auth = service.assess_dataset_session(db, dataset_id, "cowrie", "connection-only", retrain=False)
            assert no_auth.status == "no_authentication"
    finally:
        with engine().begin() as connection:
            connection.execute(delete(Dataset).where(Dataset.id == dataset_id))
