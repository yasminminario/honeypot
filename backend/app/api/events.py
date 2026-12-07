from datetime import timezone
from ipaddress import IPv4Address, IPv6Address
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import cast, func, select
from sqlalchemy.dialects.postgresql import INET
from sqlalchemy.orm import Session

from ..auth import operator
from ..db import database
from ..models import Dataset, Event
from ..schemas import EventPage, EventResponse, EventTimestamp

router = APIRouter(prefix="/datasets/{dataset_id}/events", dependencies=[Depends(operator)])


@router.get("", responses={400: {"description": "Reversed time range, scoped IPv6 address, or mixed legacy parameters"}})
def events(
    dataset_id: UUID,
    request: Request,
    db: Session = Depends(database),
    from_time: Annotated[EventTimestamp | None, Query(alias="from", description="Inclusive ISO 8601 lower bound with timezone")] = None,
    to_time: Annotated[EventTimestamp | None, Query(alias="to", description="Inclusive ISO 8601 upper bound with timezone")] = None,
    event_type: Annotated[str | None, Query(max_length=100, pattern=r"^[^\x00]*$", description="Exact event type")] = None,
    source_ip: Annotated[IPv4Address | IPv6Address | None, Query(description="Exact IPv4 or IPv6 address without a scope ID")] = None,
    username: Annotated[str | None, Query(max_length=255, pattern=r"^[^\x00]*$", description="Exact username")] = None,
    simulated_success: Annotated[bool | None, Query(description="Authentication outcome; excludes null outcomes when supplied")] = None,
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
    if source_ip is not None and getattr(source_ip, "scope_id", None) is not None:
        raise HTTPException(400, "Source IP must not include a scope ID")
    if from_time is not None and to_time is not None and from_time > to_time:
        raise HTTPException(400, "from must be at or before to")

    # Keep the count and page queries on the same snapshot during ingestion.
    db.connection(execution_options={"isolation_level": "REPEATABLE READ"})
    if db.get(Dataset, dataset_id) is None:
        raise HTTPException(404, "Dataset not found")
    filters = [Event.dataset_id == dataset_id]
    if from_time is not None:
        filters.append(Event.occurred_at >= from_time.astimezone(timezone.utc))
    if to_time is not None:
        filters.append(Event.occurred_at <= to_time.astimezone(timezone.utc))
    if event_type is not None:
        filters.append(Event.event_type == event_type)
    if source_ip is not None:
        filters.append(Event.source_ip == cast(str(source_ip), INET))
    if username is not None:
        filters.append(Event.username == username)
    if simulated_success is not None:
        filters.append(Event.simulated_success == simulated_success)

    sorting = (Event.occurred_at.desc(), Event.id.desc()) if order == "desc" else (
        Event.occurred_at.asc(), Event.id.asc(),
    )
    query = select(Event).where(*filters).order_by(*sorting)
    if limit is not None:
        return db.scalars(query.limit(limit)).all()

    total = db.scalar(select(func.count()).select_from(Event).where(*filters))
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
