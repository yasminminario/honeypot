from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import operator
from ..db import database
from ..models import Dataset, Event
from ..schemas import DatasetResponse

router = APIRouter(prefix="/datasets", dependencies=[Depends(operator)])


@router.get("", response_model=list[DatasetResponse])
def datasets(db: Session = Depends(database)):
    rows = db.execute(
        select(
            Dataset.id,
            Dataset.name,
            Dataset.source_type,
            Dataset.description,
            Dataset.created_at,
            func.count(Event.id).label("event_count"),
            func.max(Event.occurred_at).label("last_ingested_at"),
        )
        .outerjoin(Event, Event.dataset_id == Dataset.id)
        .group_by(Dataset.id)
        .order_by(Dataset.name, Dataset.id)
    ).all()
    return [DatasetResponse(**row._mapping) for row in rows]
