"""Fit and score dataset-scoped SSH authentication sessions."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import logging
from math import cos, log1p, sin, tau
from threading import Lock
from typing import Literal
from uuid import UUID

from sklearn.ensemble import IsolationForest
from sqlalchemy import func, select

from ..db import engine
from ..models import Dataset, Event
from .findings import FAILED_EVENT_TYPE, SUCCESS_EVENT_TYPE

MODEL_VERSION = "session-iforest-v1"
MIN_TRAINING = 30
MIN_HELD_OUT = 5
MAX_SESSIONS = 2_000
MAX_RESULTS = 50
QUIET_PERIOD = timedelta(minutes=30)
MODEL_CONFIG = dict(n_estimators=100, max_samples="auto", contamination=0.05, random_state=42, n_jobs=1)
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
        duration = (self.ended_at - self.started_at).total_seconds()
        return BehaviorFeatures(
            self.failed_attempts,
            self.simulated_successes / attempts,
            duration,
            attempts * 60 / max(duration, 1),
        )

    def vector(self):
        feature = self.features
        utc = self.started_at.astimezone(timezone.utc)
        phase = tau * (utc.hour * 3600 + utc.minute * 60 + utc.second) / 86_400
        return (
            log1p(feature.failed_attempts), feature.success_ratio,
            log1p(feature.duration_seconds), log1p(feature.attempts_per_minute),
            sin(phase), cos(phase),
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
class Analysis:
    status: Literal["not_trained", "training", "insufficient_data", "ready", "error"]
    model_version: str = MODEL_VERSION
    available_sessions: int = 0
    training_sessions: int = 0
    scored_sessions: int = 0
    analysis_time: datetime | None = None
    training_cutoff: datetime | None = None
    anomaly_count: int = 0
    items: tuple[Anomaly, ...] = ()
    message: str | None = None


def fit_baseline(baseline: list[SessionBehavior]) -> IsolationForest | None:
    vectors = [row.vector() for row in baseline]
    if len(vectors) < MIN_TRAINING or len(set(vectors)) < 2:
        return None
    return IsolationForest(**MODEL_CONFIG).fit(vectors)


def score_sessions(model: IsolationForest, sessions: list[SessionBehavior]) -> list[Anomaly]:
    scores = -model.decision_function([row.vector() for row in sessions])
    return [
        Anomaly(row.session_key, row.started_at, row.ended_at, float(score), row.features)
        for row, score in zip(sessions, scores, strict=True)
    ]


def assess_sessions(sessions: list[SessionBehavior], analysis_time: datetime) -> Analysis:
    ordered = sorted(sessions, key=lambda row: (row.started_at, row.ended_at, row.session_key))
    count = len(ordered)
    if count < MIN_TRAINING + MIN_HELD_OUT:
        return Analysis(
            "insufficient_data", available_sessions=count, analysis_time=analysis_time,
            message=f"At least {MIN_TRAINING + MIN_HELD_OUT} eligible sessions are required.",
        )

    split = min(max(MIN_TRAINING, count * 4 // 5), count - MIN_HELD_OUT)
    holdout = ordered[split:]
    cutoff = holdout[0].started_at
    # Keep training sessions entirely before the held-out period.
    baseline = [row for row in ordered[:split] if row.ended_at < cutoff]
    model = fit_baseline(baseline)
    if model is None:
        return Analysis(
            "insufficient_data", available_sessions=count, training_sessions=len(baseline),
            analysis_time=analysis_time, training_cutoff=cutoff,
            message="The earlier period needs at least 30 varied sessions that end before the scoring period.",
        )

    anomalies = [item for item in score_sessions(model, holdout) if item.score > 0]
    anomalies.sort(key=lambda result: (-result.score, result.started_at, result.session_key))
    return Analysis(
        "ready", available_sessions=count, training_sessions=len(baseline), scored_sessions=len(holdout),
        analysis_time=analysis_time, training_cutoff=cutoff, anomaly_count=len(anomalies),
        items=tuple(anomalies[:MAX_RESULTS]),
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
            result = assess_sessions(load_sessions(dataset_id, analysis_time), analysis_time)
        except Exception as error:
            logger.error("Behavioral analysis failed for dataset %s (%s).", dataset_id, type(error).__name__)
            result = Analysis("error", analysis_time=analysis_time, message="Analysis failed. Try again.")
        with self._lock:
            self._results[dataset_id] = result
            self._running = False


analysis_jobs = AnalysisJobs()
