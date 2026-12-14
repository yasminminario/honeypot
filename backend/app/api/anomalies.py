from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..auth import operator, require_origin
from ..db import database
from ..models import Dataset
from ..services.anomalies import Analysis, analysis_jobs

router = APIRouter(prefix="/datasets/{dataset_id}/anomalies", dependencies=[Depends(operator)])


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
