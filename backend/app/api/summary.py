from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import Date, cast, func, select
from sqlalchemy.orm import Session

from ..auth import operator
from ..db import database
from ..models import Dataset, Event

router = APIRouter(prefix="/datasets", dependencies=[Depends(operator)])


class ActivityDay(BaseModel):
    date: date
    event_count: int


class UsernameCount(BaseModel):
    username: str
    event_count: int


class SourceIPCount(BaseModel):
    source_ip: str
    event_count: int


class DatasetSummary(BaseModel):
    event_count: int
    session_count: int
    failed_login_count: int
    successful_login_count: int
    daily_activity: list[ActivityDay]
    top_usernames: list[UsernameCount]
    top_source_ips: list[SourceIPCount]


@router.get("/{dataset_id}/summary", response_model=DatasetSummary)
def summary(dataset_id: UUID, db: Session = Depends(database)):
    # Keep every aggregate on the same snapshot while the collector writes events.
    db.connection(execution_options={"isolation_level": "REPEATABLE READ"})
    if db.get(Dataset, dataset_id) is None:
        raise HTTPException(404, "Dataset not found")

    counts = db.execute(
        select(
            func.count().label("event_count"),
            func.count(func.distinct(Event.session_key)).label("session_count"),
            func.count().filter(Event.simulated_success.is_(False)).label("failed_login_count"),
            func.count().filter(Event.simulated_success.is_(True)).label("successful_login_count"),
        ).where(Event.dataset_id == dataset_id)
    ).one()

    utc_day = cast(func.timezone("UTC", Event.occurred_at), Date)
    activity_rows = db.execute(
        select(utc_day.label("date"), func.count().label("event_count"))
        .where(Event.dataset_id == dataset_id)
        .group_by(utc_day)
        .order_by(utc_day)
    ).all()

    username_rows = db.execute(
        select(Event.username, func.count().label("event_count"))
        .where(Event.dataset_id == dataset_id, Event.username.is_not(None))
        .group_by(Event.username)
        .order_by(func.count().desc(), Event.username.asc())
        .limit(5)
    ).all()

    source_ip_rows = db.execute(
        select(Event.source_ip, func.count().label("event_count"))
        .where(Event.dataset_id == dataset_id, Event.source_ip.is_not(None))
        .group_by(Event.source_ip)
        .order_by(func.count().desc(), Event.source_ip.asc())
        .limit(5)
    ).all()

    return DatasetSummary(
        **counts._asdict(),
        daily_activity=[
            ActivityDay(date=day, event_count=event_count)
            for day, event_count in activity_rows
        ],
        top_usernames=[
            UsernameCount(username=username, event_count=event_count)
            for username, event_count in username_rows
        ],
        top_source_ips=[
            SourceIPCount(source_ip=str(source_ip), event_count=event_count)
            for source_ip, event_count in source_ip_rows
        ],
    )
