from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..auth import operator, require_origin
from ..db import database
from ..models import Dataset, Event, SessionBehaviorLabel
from ..schemas import SessionBehaviorLabelIn, SessionBehaviorLabelResponse
from ..services.anomalies import Analysis, analysis_jobs, authentication_filter
from ..services.session_assessment import (
    SessionAssessment, assess_dataset_session, session_models,
)

router = APIRouter(prefix="/datasets/{dataset_id}/anomalies", dependencies=[Depends(operator)])


@router.post("/session", dependencies=[Depends(require_origin)])
def assess_session(
    dataset_id: UUID, session_key: str = Query(min_length=1, max_length=128),
    retrain: bool = False, db: Session = Depends(database),
) -> SessionAssessment:
    db.connection(execution_options={"isolation_level": "REPEATABLE READ"})
    dataset = db.get(Dataset, dataset_id)
    if dataset is None or "\x00" in session_key:
        raise HTTPException(404, "Dataset or session not found")
    result = assess_dataset_session(db, dataset_id, dataset.source_type, session_key, retrain=retrain)
    if result is None:
        raise HTTPException(404, "Session not found")
    return result


def existing_dataset(dataset_id: UUID, db: Session = Depends(database)) -> UUID:
    if db.get(Dataset, dataset_id) is None:
        raise HTTPException(404, "Dataset not found")
    return dataset_id


@router.get("")
def anomalies(dataset_id: UUID = Depends(existing_dataset)) -> Analysis:
    """Read the status and results of the latest analysis snapshot."""
    return analysis_jobs.get(dataset_id)


@router.post("/train", status_code=202, dependencies=[Depends(require_origin)])
def train(dataset_id: UUID = Depends(existing_dataset)) -> Analysis:
    """Schedule supervised training from labeled sessions and inference on unlabeled sessions."""
    status = analysis_jobs.start(dataset_id)
    if status is None:
        raise HTTPException(409, "An analysis is already running. Try again when it finishes.")
    return status


@router.get("/labels", response_model=list[SessionBehaviorLabelResponse])
def list_labels(dataset_id: UUID = Depends(existing_dataset), db: Session = Depends(database)):
    return db.scalars(
        select(SessionBehaviorLabel).where(
            SessionBehaviorLabel.dataset_id == dataset_id,
        ).order_by(SessionBehaviorLabel.session_key)
    ).all()


@router.put(
    "/labels", response_model=SessionBehaviorLabelResponse,
    dependencies=[Depends(require_origin)],
)
def set_label(
    payload: SessionBehaviorLabelIn,
    dataset_id: UUID = Depends(existing_dataset),
    db: Session = Depends(database),
):
    dataset = db.get(Dataset, dataset_id)
    if dataset is None:
        raise HTTPException(404, "Dataset not found")
    session_exists = db.scalar(select(func.count()).select_from(Event).where(
        Event.dataset_id == dataset_id,
        Event.session_key == payload.session_key,
        authentication_filter(dataset.source_type),
    ))
    if not session_exists:
        raise HTTPException(404, "Authentication session not found")

    statement = insert(SessionBehaviorLabel).values(
        dataset_id=dataset_id,
        session_key=payload.session_key,
        label=payload.label,
        label_source="operator",
    ).on_conflict_do_update(
        index_elements=["dataset_id", "session_key"],
        set_={"label": payload.label, "label_source": "operator", "updated_at": func.now()},
    )
    db.execute(statement)
    db.commit()
    session_models.invalidate(dataset_id)
    return db.get(SessionBehaviorLabel, (dataset_id, payload.session_key))
