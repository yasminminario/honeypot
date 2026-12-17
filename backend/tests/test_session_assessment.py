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
from backend.app.models import Dataset, Event
from backend.app.services import session_assessment as service
from backend.app.services.anomalies import SessionBehavior
from ml.evaluation.evaluate import evaluate


def test_cache_reuses_only_compatible_history_and_supports_explicit_retraining(monkeypatch):
    models = service.SessionModels()
    dataset, other = uuid4(), uuid4()
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)

    def row(index, *, end=None):
        instant = start + timedelta(days=index)
        return SessionBehavior(str(index), instant, end or instant + timedelta(seconds=index + 1), index + 1, 0)

    calls = []
    original = service.fit_baseline

    def capture_fit(rows):
        calls.append(rows)
        return original(rows)

    monkeypatch.setattr(service, "fit_baseline", capture_fit)
    target = row(35)
    history = [row(i) for i in range(35)] + [target, row(36), row(34, end=target.started_at)]
    first = models.assess(dataset, "cowrie", target, target.started_at, history)
    assert first.status == "ready" and first.training_sessions == 35
    assert all(r.ended_at < target.started_at and r.session_key != target.session_key for r in calls[0])
    assert models.assess(dataset, "cowrie", row(36), row(36).started_at, history).model_reused
    assert len(calls) == 1
    assert not models.assess(dataset, "cowrie", target, target.started_at, history, retrain=True).model_reused
    assert len(calls) == 2
    early = row(29)
    assert models.assess(dataset, "cowrie", early, early.started_at, history).status == "insufficient_data"
    assert models.assess(other, "external", target, target.started_at, []).status == "insufficient_data"


def test_session_assessment_api_uses_selected_dataset_and_historical_baseline(monkeypatch):
    origin = "http://localhost:8000"
    monkeypatch.setenv("DEMO_USERNAME", "operator")
    monkeypatch.setenv("SESSION_SIGNING_KEY", "session-assessment-test")
    monkeypatch.setenv("ALLOWED_ORIGINS", origin)
    monkeypatch.setattr(service, "session_models", service.SessionModels())
    with TestClient(app, base_url=origin) as client:
        synthetic = f"/api/v1/datasets/{SYNTHETIC_DATASET_ID}/anomalies/session"
        request = dict(params={"session_key": "behavior-demo-60"}, headers={"origin": origin})
        assert client.post(synthetic, **request).status_code == 401
        client.cookies.set(COOKIE, signer().dumps("operator"))
        first = client.post(synthetic, **request)
        assert first.status_code == 200
        assert first.json()["training_sessions"] == 75
        assert first.json()["assessment"]["session_key"] == "behavior-demo-60"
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
    assert (result["training_samples"], result["evaluated_samples"]) == (80, 40)
    assert result["model_configuration"]["random_state"] == 42
    assert sum(map(sum, result["isolation_forest"]["confusion_matrix"])) == 40
    assert result["by_pattern"]["short_failure_sequence"]["total"] == 7


def test_database_cutoff_uses_connection_and_excludes_overlapping_closure():
    dataset_id = uuid4()
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    rows = []

    def add(key, timestamp, kind, outcome):
        rows.append(dict(
            dataset_id=dataset_id, session_key=key, fingerprint=uuid4().hex * 2,
            occurred_at=timestamp, event_type=kind, simulated_success=outcome,
        ))

    for day in range(32):
        at = start + timedelta(days=day, seconds=day)
        add(f"history-{day}", at, "cowrie.login.failed", False)
    cutoff = start + timedelta(days=31, hours=1)
    add("history-31", cutoff + timedelta(minutes=1), "cowrie.session.closed", None)
    add("target", cutoff, "cowrie.session.connect", None)
    add("target", cutoff + timedelta(minutes=2), "cowrie.login.failed", False)
    add("connection-only", cutoff + timedelta(minutes=3), "cowrie.session.connect", None)

    with engine().begin() as connection:
        connection.execute(Dataset.__table__.insert(), {"id": dataset_id, "name": "Test", "source_type": "cowrie"})
        connection.execute(Event.__table__.insert(), rows)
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
