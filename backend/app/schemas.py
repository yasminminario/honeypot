from datetime import datetime
from ipaddress import IPv4Address, IPv6Address
from typing import Annotated, Literal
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


class FindingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    rule: Literal["F-01", "F-02", "F-03"]
    title: str
    severity: Literal["low", "medium", "high"]
    dataset_id: UUID
    grouping_field: Literal["source_ip", "username"]
    grouping_value: str
    window_start: datetime
    window_end: datetime
    event_count: int
    failed_attempt_count: int
    simulated_success_count: int
    simulated_success_label: str | None
    description: str
    evidence_event_ids: list[UUID]


class FindingsSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    total: int
    by_rule: dict[str, int]
    by_severity: dict[str, int]


class FindingRuleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    severity: str
    description: str


class FindingsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    dataset_id: UUID
    items: list[FindingResponse]
    total: int
    summary: FindingsSummary
    rules: list[FindingRuleResponse]
    scope_description: str
    limitations: str


class SessionSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    dataset_id: UUID
    session_key: str
    started_at: datetime
    ended_at: datetime
    source_ip: IPv4Address | IPv6Address | None
    event_count: int
    failed_login_count: int
    successful_login_count: int


class SessionPage(BaseModel):
    items: list[SessionSummary]
    page: int
    page_size: int
    total: int
    total_pages: int


class SessionDetailResponse(SessionSummary):
    events: list[EventResponse]
