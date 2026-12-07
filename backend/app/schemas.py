from datetime import datetime
from ipaddress import IPv4Address, IPv6Address
from typing import Annotated
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, BeforeValidator, ConfigDict, Field


def require_iso_timestamp(value):
    if isinstance(value, str) and len(value) > 10 and value[10] == "T":
        return value
    raise ValueError("Expected an ISO 8601 timestamp with a timezone")


EventTimestamp = Annotated[AwareDatetime, BeforeValidator(require_iso_timestamp)]


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=1, max_length=1024)


class DatasetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    source_type: str
    description: str | None
    created_at: datetime


class EventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    dataset_id: UUID
    session_key: str
    occurred_at: datetime
    event_type: str
    source_ip: IPv4Address | IPv6Address | None
    username: str | None
    simulated_success: bool | None


class EventPage(BaseModel):
    items: list[EventResponse]
    page: int
    page_size: int
    total: int
    total_pages: int
