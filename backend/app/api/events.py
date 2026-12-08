from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import operator
from ..db import database
from ..models import Dataset, Event
from ..schemas import EventPage, EventResponse
from ..services.filters import EventFilterQuery, event_filter_params

router = APIRouter(prefix="/datasets/{dataset_id}/events", dependencies=[Depends(operator)])


@router.get("", responses={400: {"description": "Reversed time range, scoped IPv6 address, or mixed legacy parameters"}})
def events(
    dataset_id: UUID,
    request: Request,
    db: Session = Depends(database),
    filters: EventFilterQuery = Depends(event_filter_params),
    page: Annotated[int, Query(ge=1, description="Requested page, starting at 1")] = 1,
    page_size: Annotated[int, Query(ge=1, le=100, description="Maximum number of items on the page")] = 25,
    order: Annotated[Literal["asc", "desc"], Query(description="Direction for both occurred_at and id")] = "desc",
    limit: Annotated[int | None, Query(ge=1, le=100, deprecated=True, description="Legacy array response. Use on its own.")] = None,
) -> EventPage | list[EventResponse]:
    """List dataset events with AND filters and stable pagination.

    The page envelope includes matching counts before pagination. Empty or out-of-range
    pages have no items and retain the requested page number.
    """
    if limit is not None and set(request.query_params) != {"limit"}:
        raise HTTPException(400, "Use limit on its own, or use page and page_size")
    conditions = filters.to_conditions(dataset_id)

    # Keep the count and page queries on the same snapshot during ingestion.
    db.connection(execution_options={"isolation_level": "REPEATABLE READ"})
    if db.get(Dataset, dataset_id) is None:
        raise HTTPException(404, "Dataset not found")

    sorting = (Event.occurred_at.desc(), Event.id.desc()) if order == "desc" else (
        Event.occurred_at.asc(), Event.id.asc(),
    )
    query = select(Event).where(*conditions).order_by(*sorting)
    if limit is not None:
        return db.scalars(query.limit(limit)).all()

    total = db.scalar(select(func.count()).select_from(Event).where(*conditions))
    offset = (page - 1) * page_size
    items = db.scalars(query.offset(offset).limit(page_size)).all() if offset < total else []
    return EventPage(
        items=items, page=page, page_size=page_size, total=total,
        total_pages=(total + page_size - 1) // page_size,
    )


@router.get("/{event_id}", response_model=EventResponse)
def event(dataset_id: UUID, event_id: UUID, db: Session = Depends(database)):
    result = db.scalar(select(Event).where(Event.dataset_id == dataset_id, Event.id == event_id))
    if result is None:
        raise HTTPException(404, "Event not found")
    return result
