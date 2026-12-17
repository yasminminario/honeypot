"""Train dataset-scoped session classification models and run unlabeled inference."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import logging
from math import cos, log1p, sin, tau
from threading import Lock
from typing import Literal
from uuid import UUID

from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sqlalchemy import func, select

from ..db import engine
from ..models import Dataset, Event, SessionBehaviorLabel
from .findings import FAILED_EVENT_TYPE, SUCCESS_EVENT_TYPE

MODEL_VERSION = "session-rf-v1"
ISOLATION_FOREST_VERSION = "session-iforest-v1"
MIN_LABELS_PER_CLASS = 5
MAX_SESSIONS = 2_000
MAX_RESULTS = 50
QUIET_PERIOD = timedelta(minutes=30)
MODEL_CONFIG = dict(
    n_estimators=300, max_features="sqrt", min_samples_leaf=2,
    class_weight="balanced_subsample", random_state=42, n_jobs=1,
)
ISOLATION_FOREST_CONFIG = dict(
    n_estimators=100, max_samples="auto", contamination=0.05, random_state=42, n_jobs=1,
)
LABELS = frozenset({"anomalous", "not_anomalous", "unlabeled"})
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SessionBehavior:
    session_key: str
    started_at: datetime
    ended_at: datetime
    failed_attempts: int
    simulated_successes: int

    @property
    def features(self):
        attempts = self.failed_attempts + self.simulated_successes
        duration = max((self.ended_at - self.started_at).total_seconds(), 0.0)
        return BehaviorFeatures(
            self.failed_attempts,
            self.simulated_successes / attempts if attempts else 0.0,
            duration,
            attempts * 60 / max(duration, 0.001) if attempts > 1 and duration > 0 else 0.0,
        )

    def vector(self):
        feature = self.features
        utc = self.started_at.astimezone(timezone.utc)
        phase = tau * (utc.hour * 3600 + utc.minute * 60 + utc.second) / 86_400
        return (
            log1p(feature.failed_attempts), feature.success_ratio,
            log1p(feature.duration_seconds), log1p(feature.attempts_per_minute),
            log1p(self.simulated_successes),
            sin(phase), cos(phase),
        )

    def isolation_forest_vector(self):
        attempts = self.failed_attempts + self.simulated_successes
        duration = max((self.ended_at - self.started_at).total_seconds(), 0.0)
        success_ratio = self.simulated_successes / attempts if attempts else 0.0
        legacy_rate = attempts * 60 / max(duration, 1)
        utc = self.started_at.astimezone(timezone.utc)
        phase = tau * (utc.hour * 3600 + utc.minute * 60 + utc.second) / 86_400
        return (
            log1p(self.failed_attempts), success_ratio, log1p(duration),
            log1p(legacy_rate), sin(phase), cos(phase),
        )


@dataclass(frozen=True)
class BehaviorFeatures:
    failed_attempts: int
    success_ratio: float
    duration_seconds: float
    attempts_per_minute: float


@dataclass(frozen=True)
class Anomaly:
    session_key: str
    started_at: datetime
    ended_at: datetime
    score: float
    features: BehaviorFeatures


@dataclass(frozen=True)
class Prediction:
    session_key: str
    started_at: datetime
    ended_at: datetime
    prediction: Literal["anomalous", "not_anomalous"]
    features: BehaviorFeatures


@dataclass(frozen=True)
class Analysis:
    status: Literal["not_trained", "training", "insufficient_data", "ready", "error"]
    model_version: str = MODEL_VERSION
    available_sessions: int = 0
    training_sessions: int = 0
    training_anomalous_sessions: int = 0
    training_non_anomalous_sessions: int = 0
    scored_sessions: int = 0
    unlabeled_sessions: int = 0
    analysis_time: datetime | None = None
    training_cutoff: datetime | None = None
    anomaly_count: int = 0
    non_anomaly_count: int = 0
    items: tuple[Prediction, ...] = ()
    message: str | None = None


def fit_baseline(baseline: list[SessionBehavior]) -> IsolationForest | None:
    vectors = [row.isolation_forest_vector() for row in baseline]
    if len(vectors) < 30 or len(set(vectors)) < 2:
        return None
    return IsolationForest(**ISOLATION_FOREST_CONFIG).fit(vectors)


def score_sessions(model: IsolationForest, sessions: list[SessionBehavior]) -> list[Anomaly]:
    scores = -model.decision_function([row.isolation_forest_vector() for row in sessions])
    return [
        Anomaly(row.session_key, row.started_at, row.ended_at, float(score), row.features)
        for row, score in zip(sessions, scores, strict=True)
    ]


def fit_classifier(
    sessions: list[SessionBehavior], labels: dict[str, str],
) -> tuple[RandomForestClassifier | None, int, int]:
    unknown_labels = set(labels.values()) - LABELS
    if unknown_labels:
        raise ValueError(f"Unknown session labels: {', '.join(sorted(unknown_labels))}")
    training = [
        row for row in sessions
        if labels.get(row.session_key) in ("anomalous", "not_anomalous")
    ]
    anomalous_count = sum(labels[row.session_key] == "anomalous" for row in training)
    normal_count = len(training) - anomalous_count
    if min(anomalous_count, normal_count) < MIN_LABELS_PER_CLASS:
        return None, anomalous_count, normal_count
    vectors = [row.vector() for row in training]
    if len(set(vectors)) < 2:
        return None, anomalous_count, normal_count
    model = RandomForestClassifier(**MODEL_CONFIG)
    model.fit(vectors, [labels[row.session_key] == "anomalous" for row in training])
    return model, anomalous_count, normal_count


def predict_sessions(
    model: RandomForestClassifier, sessions: list[SessionBehavior],
) -> list[Prediction]:
    predicted = model.predict([row.vector() for row in sessions])
    return [
        Prediction(
            row.session_key, row.started_at, row.ended_at,
            "anomalous" if is_anomalous else "not_anomalous", row.features,
        )
        for row, is_anomalous in zip(sessions, predicted, strict=True)
    ]


def assess_sessions(
    sessions: list[SessionBehavior], labels: dict[str, str], analysis_time: datetime,
) -> Analysis:
    ordered = sorted(sessions, key=lambda row: (row.started_at, row.ended_at, row.session_key))
    training = [
        row for row in ordered
        if labels.get(row.session_key) in ("anomalous", "not_anomalous")
    ]
    model, anomalous_count, normal_count = fit_classifier(ordered, labels)
    if model is None:
        return Analysis(
            "insufficient_data", available_sessions=len(ordered),
            training_sessions=len(training), training_anomalous_sessions=anomalous_count,
            training_non_anomalous_sessions=normal_count,
            unlabeled_sessions=sum(labels.get(row.session_key, "unlabeled") == "unlabeled" for row in ordered),
            analysis_time=analysis_time,
            message=f"At least {MIN_LABELS_PER_CLASS} labeled sessions per class are required.",
        )

    unlabeled = [
        row for row in ordered
        if labels.get(row.session_key, "unlabeled") == "unlabeled"
    ]
    predictions = predict_sessions(model, unlabeled)
    predictions.sort(key=lambda result: (
        result.prediction != "anomalous", result.started_at, result.session_key,
    ))
    anomaly_count = sum(item.prediction == "anomalous" for item in predictions)
    visible_predictions = (
        [item for item in predictions if item.prediction == "anomalous"][:MAX_RESULTS]
        + [item for item in predictions if item.prediction == "not_anomalous"][:MAX_RESULTS]
    )
    return Analysis(
        "ready", available_sessions=len(ordered), training_sessions=len(training),
        training_anomalous_sessions=anomalous_count,
        training_non_anomalous_sessions=normal_count, scored_sessions=len(predictions),
        unlabeled_sessions=len(unlabeled), analysis_time=analysis_time,
        anomaly_count=anomaly_count, non_anomaly_count=len(predictions) - anomaly_count,
        items=tuple(visible_predictions),
    )


def authentication_filter(source_type: str):
    if source_type == "external":
        return Event.simulated_success.is_not(None)
    return (
        ((Event.event_type == FAILED_EVENT_TYPE) & Event.simulated_success.is_(False))
        | ((Event.event_type == SUCCESS_EVENT_TYPE) & Event.simulated_success.is_(True))
    )


def load_sessions(dataset_id: UUID, analysis_time: datetime) -> list[SessionBehavior]:
    # Aggregate authentication events and exclude sessions still active at the cutoff.
    ended_at = func.max(Event.occurred_at)
    with engine().connect() as connection:
        source_type = connection.scalar(select(Dataset.source_type).where(Dataset.id == dataset_id))
        outcome_filter = authentication_filter(source_type)
        query = select(
            Event.session_key,
            func.min(Event.occurred_at).label("started_at"),
            ended_at.label("ended_at"),
            func.count().filter(Event.simulated_success.is_(False)).label("failed_attempts"),
            func.count().filter(Event.simulated_success.is_(True)).label("simulated_successes"),
        ).where(
            Event.dataset_id == dataset_id,
            outcome_filter,
        ).group_by(Event.session_key).having(
            ended_at <= analysis_time - QUIET_PERIOD,
        ).order_by(ended_at.desc(), Event.session_key).limit(MAX_SESSIONS)
        return [SessionBehavior(**row) for row in connection.execute(query).mappings()]


def load_labels(dataset_id: UUID) -> dict[str, str]:
    with engine().connect() as connection:
        query = select(
            SessionBehaviorLabel.session_key, SessionBehaviorLabel.label,
        ).where(SessionBehaviorLabel.dataset_id == dataset_id)
        return dict(connection.execute(query).all())


class AnalysisJobs:
    """Keep immutable results per dataset and allow one background job at a time."""

    def __init__(self):
        self._lock = Lock()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="behavioral-analysis")
        self._results: dict[UUID, Analysis] = {}
        self._running = False

    def get(self, dataset_id: UUID) -> Analysis:
        with self._lock:
            return self._results.get(dataset_id, Analysis("not_trained"))

    def start(self, dataset_id: UUID) -> Analysis | None:
        with self._lock:
            if self._running:
                return None
            active = Analysis("training")
            self._results[dataset_id] = active
            self._running = True
            self._executor.submit(self._run, dataset_id)
            return active

    def _run(self, dataset_id: UUID):
        analysis_time = datetime.now(timezone.utc)
        try:
            result = assess_sessions(
                load_sessions(dataset_id, analysis_time), load_labels(dataset_id), analysis_time,
            )
        except Exception as error:
            logger.error("Behavioral analysis failed for dataset %s (%s).", dataset_id, type(error).__name__)
            result = Analysis("error", analysis_time=analysis_time, message="Analysis failed. Try again.")
        with self._lock:
            self._results[dataset_id] = result
            self._running = False


analysis_jobs = AnalysisJobs()
