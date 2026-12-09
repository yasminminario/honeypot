from ipaddress import IPv4Address, IPv6Address, ip_address
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import operator
from ..db import database
from ..models import Dataset, Event
from ..schemas import EventResponse, SessionDetailResponse, SessionPage, SessionSummary

router = APIRouter(prefix="/datasets/{dataset_id}/sessions", dependencies=[Depends(operator)])


def _require_dataset(db: Session, dataset_id: UUID) -> None:
    """Pin snapshot isolation and ensure the requested dataset exists."""
    db.connection(execution_options={"isolation_level": "REPEATABLE READ"})
    if db.get(Dataset, dataset_id) is None:
        raise HTTPException(404, "Dataset not found")


def _pick_session_source_ip(rows) -> IPv4Address | IPv6Address | None:
    """Return the lowest canonical non-null source IP, matching PostgreSQL MIN(INET)."""
    addresses = [ip_address(str(row.source_ip)) for row in rows if row.source_ip is not None]
    if not addresses:
        return None
    return min(addresses, key=lambda addr: (addr.version, int(addr)))


@router.get(
    "",
    response_model=SessionPage,
    responses={404: {"description": "Dataset not found"}},
)
def sessions(
    dataset_id: UUID,
    db: Session = Depends(database),
    page: Annotated[int, Query(ge=1, description="Requested page, starting at 1")] = 1,
    page_size: Annotated[int, Query(ge=1, le=100, description="Maximum number of items on the page")] = 25,
    order: Annotated[
        Literal["asc", "desc"],
        Query(description="Timeline direction ordered by ended_at, started_at, and session_key"),
    ] = "desc",
) -> SessionPage:
    """Aggregate dataset events by session_key with stable timeline ordering and pagination."""
    _require_dataset(db, dataset_id)

    total = db.scalar(
        select(func.count(func.distinct(Event.session_key))).where(Event.dataset_id == dataset_id)
    ) or 0
    total_pages = (total + page_size - 1) // page_size
    offset = (page - 1) * page_size
    if offset >= total:
        return SessionPage(
            items=[],
            page=page,
            page_size=page_size,
            total=total,
            total_pages=total_pages,
        )

    started_at = func.min(Event.occurred_at)
    ended_at = func.max(Event.occurred_at)
    sorting = (
        (ended_at.desc(), started_at.desc(), Event.session_key.desc())
        if order == "desc"
        else (ended_at.asc(), started_at.asc(), Event.session_key.asc())
    )
    query = (
        select(
            Event.dataset_id.label("dataset_id"),
            Event.session_key.label("session_key"),
            started_at.label("started_at"),
            ended_at.label("ended_at"),
            func.min(Event.source_ip).label("source_ip"),
            func.count().label("event_count"),
            func.count().filter(Event.simulated_success.is_(False)).label("failed_login_count"),
            func.count().filter(Event.simulated_success.is_(True)).label("successful_login_count"),
        )
        .where(Event.dataset_id == dataset_id)
        .group_by(Event.dataset_id, Event.session_key)
        .order_by(*sorting)
        .offset(offset)
        .limit(page_size)
    )
    rows = db.execute(query).mappings().all()
    items = [SessionSummary(**row) for row in rows]
    return SessionPage(
        items=items,
        page=page,
        page_size=page_size,
        total=total,
        total_pages=total_pages,
    )


@router.get(
    "/{session_key:path}",
    response_model=SessionDetailResponse,
    responses={404: {"description": "Dataset or session not found"}},
)
def session_detail(
    dataset_id: UUID,
    session_key: str,
    db: Session = Depends(database),
    order: Annotated[
        Literal["asc", "desc"],
        Query(description="Deterministic event order by occurred_at and event id"),
    ] = "asc",
) -> SessionDetailResponse:
    """Return summary metadata and deterministically ordered events for one session."""
    _require_dataset(db, dataset_id)
    if not session_key or "\x00" in session_key or len(session_key) > 128:
        raise HTTPException(404, "Session not found")

    sorting = (
        (Event.occurred_at.asc(), Event.id.asc())
        if order == "asc"
        else (Event.occurred_at.desc(), Event.id.desc())
    )
    rows = db.execute(
        select(
            Event.id,
            Event.dataset_id,
            Event.session_key,
            Event.occurred_at,
            Event.event_type,
            Event.source_ip,
            Event.username,
            Event.simulated_success,
        )
        .where(Event.dataset_id == dataset_id, Event.session_key == session_key)
        .order_by(*sorting)
    ).all()
    if not rows:
        raise HTTPException(404, "Session not found")

    return SessionDetailResponse(
        dataset_id=dataset_id,
        session_key=session_key,
        started_at=min(row.occurred_at for row in rows),
        ended_at=max(row.occurred_at for row in rows),
        source_ip=_pick_session_source_ip(rows),
        event_count=len(rows),
        failed_login_count=sum(1 for row in rows if row.simulated_success is False),
        successful_login_count=sum(1 for row in rows if row.simulated_success is True),
        events=[EventResponse(**row._mapping) for row in rows],
    )
