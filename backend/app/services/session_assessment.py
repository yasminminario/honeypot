"""Fit and reuse a labeled, chronological model for individual session assessments."""
from dataclasses import dataclass
from datetime import datetime
from threading import Lock
from typing import Literal
from uuid import UUID

from sklearn.ensemble import RandomForestClassifier
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..models import Event, SessionBehaviorLabel
from .anomalies import (
    LABELS, MAX_SESSIONS, MODEL_VERSION, Prediction, SessionBehavior,
    authentication_filter, fit_classifier, predict_sessions,
)


@dataclass(frozen=True)
class SessionAssessment:
    status: Literal["ready", "insufficient_data", "no_authentication"]
    source_type: str
    training_cutoff: datetime
    training_sessions: int = 0
    training_anomalous_sessions: int = 0
    training_non_anomalous_sessions: int = 0
    model_version: str = MODEL_VERSION
    model_reused: bool = False
    assessment: Prediction | None = None
    label: Literal["anomalous", "not_anomalous", "unlabeled"] = "unlabeled"


@dataclass(frozen=True)
class FittedSessionModel:
    model: RandomForestClassifier
    cutoff: datetime
    rows: frozenset[tuple[SessionBehavior, str]]
    anomalous_sessions: int
    non_anomalous_sessions: int


class SessionModels:
    def __init__(self):
        self._lock = Lock()
        self._models: dict[tuple[UUID, str], FittedSessionModel] = {}

    def invalidate(self, dataset_id: UUID):
        with self._lock:
            for key in [key for key in self._models if key[0] == dataset_id]:
                del self._models[key]

    def assess(
        self, dataset_id: UUID, source_type: str, target: SessionBehavior,
        cutoff: datetime, history: list[SessionBehavior], labels: dict[str, str],
        *, retrain: bool = False,
    ) -> SessionAssessment:
        # Exclude the target by identity even when timestamps have been corrected.
        eligible = [
            row for row in history if row.session_key != target.session_key and row.ended_at < cutoff
        ]
        training_labels = {
            row.session_key: labels[row.session_key]
            for row in eligible if labels.get(row.session_key) in ("anomalous", "not_anomalous")
        }
        training_rows = frozenset(
            (row, training_labels[row.session_key]) for row in eligible
            if row.session_key in training_labels
        )
        key = (dataset_id, source_type)
        with self._lock:
            baseline = self._models.get(key)
            reuse = (
                not retrain and baseline is not None
                and baseline.cutoff <= cutoff and baseline.rows == training_rows
            )
            if not reuse:
                model, anomalous_count, normal_count = fit_classifier(eligible, training_labels)
                if model is None:
                    return SessionAssessment(
                        "insufficient_data", source_type, cutoff, anomalous_count + normal_count,
                        training_anomalous_sessions=anomalous_count,
                        training_non_anomalous_sessions=normal_count,
                        label=labels.get(target.session_key, "unlabeled"),
                    )
                baseline = FittedSessionModel(
                    model, cutoff, training_rows, anomalous_count, normal_count,
                )
                self._models[key] = baseline

        assert baseline is not None
        return SessionAssessment(
            "ready", source_type, baseline.cutoff, len(baseline.rows),
            training_anomalous_sessions=baseline.anomalous_sessions,
            training_non_anomalous_sessions=baseline.non_anomalous_sessions,
            model_reused=reuse, assessment=predict_sessions(baseline.model, [target])[0],
            label=labels.get(target.session_key, "unlabeled"),
        )


session_models = SessionModels()


def assess_dataset_session(
    db: Session, dataset_id: UUID, source_type: str, session_key: str, *, retrain: bool,
) -> SessionAssessment | None:
    # Use the first event of any supported type as the target boundary. Require
    # every event in a baseline session to precede it, including lifecycle events.
    cutoff = db.scalar(select(func.min(Event.occurred_at)).where(
        Event.dataset_id == dataset_id, Event.session_key == session_key,
    ))
    if cutoff is None:
        return None

    auth = authentication_filter(source_type)
    auth_start = func.min(Event.occurred_at).filter(auth)
    auth_end = func.max(Event.occurred_at).filter(auth)
    last_event = func.max(Event.occurred_at)
    is_target = Event.session_key == session_key
    rows = db.execute(select(
        Event.session_key,
        auth_start.label("started_at"),
        auth_end.label("ended_at"),
        func.count().filter(auth, Event.simulated_success.is_(False)).label("failed_attempts"),
        func.count().filter(auth, Event.simulated_success.is_(True)).label("simulated_successes"),
    ).where(Event.dataset_id == dataset_id).group_by(Event.session_key).having(
        auth_end.is_not(None), or_(is_target, last_event < cutoff),
    ).order_by(is_target.desc(), last_event.desc(), Event.session_key).limit(MAX_SESSIONS + 1)).mappings()
    sessions = [SessionBehavior(**row) for row in rows]
    if not sessions or sessions[0].session_key != session_key:
        return SessionAssessment("no_authentication", source_type, cutoff)
    labels = {
        row.session_key: row.label
        for row in db.scalars(select(SessionBehaviorLabel).where(
            SessionBehaviorLabel.dataset_id == dataset_id,
        ))
        if row.label in LABELS
    }
    return session_models.assess(
        dataset_id, source_type, sessions[0], cutoff, sessions[1:], labels, retrain=retrain,
    )
