from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import operator
from ..db import database
from ..models import Dataset, Event
from ..schemas import EventResponse

router = APIRouter(prefix="/datasets/{dataset_id}/events", dependencies=[Depends(operator)])


@router.get("", response_model=list[EventResponse])
def events(dataset_id: UUID, limit: int = Query(25, ge=1, le=100), db: Session = Depends(database)):
    if db.get(Dataset, dataset_id) is None:
        raise HTTPException(404, "Dataset not found")
    query = select(Event).where(Event.dataset_id == dataset_id)
    return db.scalars(query.order_by(Event.occurred_at.desc(), Event.id.desc()).limit(limit)).all()


@router.get("/{event_id}", response_model=EventResponse)
def event(dataset_id: UUID, event_id: UUID, db: Session = Depends(database)):
    result = db.scalar(select(Event).where(Event.dataset_id == dataset_id, Event.id == event_id))
    if result is None:
        raise HTTPException(404, "Event not found")
    return result
