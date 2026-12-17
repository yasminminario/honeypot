from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..auth import operator, require_origin
from ..db import database
from ..models import Dataset
from ..services.anomalies import Analysis, analysis_jobs
from ..services.session_assessment import SessionAssessment, assess_dataset_session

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
    """Schedule an explicit training and held-out inference run."""
    status = analysis_jobs.start(dataset_id)
    if status is None:
        raise HTTPException(409, "An analysis is already running. Try again when it finishes.")
    return status
