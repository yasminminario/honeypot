from dataclasses import dataclass
from datetime import timezone
from ipaddress import IPv4Address, IPv6Address
from typing import Annotated
from uuid import UUID

from fastapi import HTTPException, Query
from sqlalchemy import cast
from sqlalchemy.dialects.postgresql import INET

from ..models import Event
from ..schemas import EventTimestamp


@dataclass(frozen=True)
class EventFilterQuery:
    """Validated query filters shared across event, finding, and export endpoints."""

    from_time: EventTimestamp | None = None
    to_time: EventTimestamp | None = None
    event_type: str | None = None
    source_ip: IPv4Address | IPv6Address | None = None
    username: str | None = None
    simulated_success: bool | None = None

    def validate(self) -> None:
        if self.source_ip is not None and getattr(self.source_ip, "scope_id", None) is not None:
            raise HTTPException(400, "Source IP must not include a scope ID")
        if self.from_time is not None and self.to_time is not None and self.from_time > self.to_time:
            raise HTTPException(400, "from must be at or before to")

    def to_conditions(self, dataset_id: UUID) -> list:
        """Build dataset-scoped SQLAlchemy filter clauses."""
        self.validate()
        conditions = [Event.dataset_id == dataset_id]
        if self.from_time is not None:
            conditions.append(Event.occurred_at >= self.from_time.astimezone(timezone.utc))
        if self.to_time is not None:
            conditions.append(Event.occurred_at <= self.to_time.astimezone(timezone.utc))
        if self.event_type is not None:
            conditions.append(Event.event_type == self.event_type)
        if self.source_ip is not None:
            conditions.append(Event.source_ip == cast(str(self.source_ip), INET))
        if self.username is not None:
            conditions.append(Event.username == self.username)
        if self.simulated_success is not None:
            conditions.append(Event.simulated_success == self.simulated_success)
        return conditions


def event_filter_params(
    from_time: Annotated[EventTimestamp | None, Query(alias="from", description="Inclusive ISO 8601 lower bound with timezone")] = None,
    to_time: Annotated[EventTimestamp | None, Query(alias="to", description="Inclusive ISO 8601 upper bound with timezone")] = None,
    event_type: Annotated[str | None, Query(max_length=100, pattern=r"^[^\x00]*$", description="Exact event type")] = None,
    source_ip: Annotated[IPv4Address | IPv6Address | None, Query(description="Exact IPv4 or IPv6 address without a scope ID")] = None,
    username: Annotated[str | None, Query(max_length=255, pattern=r"^[^\x00]*$", description="Exact username")] = None,
    simulated_success: Annotated[bool | None, Query(description="Authentication outcome; excludes null outcomes when supplied")] = None,
) -> EventFilterQuery:
    return EventFilterQuery(
        from_time=from_time,
        to_time=to_time,
        event_type=event_type,
        source_ip=source_ip,
        username=username,
        simulated_success=simulated_success,
    )
