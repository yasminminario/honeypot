from datetime import datetime
from ipaddress import IPv4Address, IPv6Address
import re
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

EVENT_TYPE_RE = re.compile(r"^[a-zA-Z0-9._:-]+$")
FORBIDDEN_SECRET_KEYS = frozenset({
    "password",
    "passwd",
    "pwd",
    "secret",
    "token",
    "access_token",
    "refresh_token",
    "id_token",
    "api_key",
    "apikey",
    "cookie",
    "cookies",
    "session_cookie",
    "authorization",
    "private_key",
    "credential",
    "credentials",
    "passphrase",
    "jwt",
    "session_token",
})
FORBIDDEN_KEY_SUFFIXES = (
    "_password",
    "_passwd",
    "_secret",
    "_token",
    "_cookie",
    "_api_key",
    "_private_key",
)


def is_forbidden_secret_key(key: str) -> bool:
    normalized = key.strip().lower()
    return normalized in FORBIDDEN_SECRET_KEYS or normalized.endswith(FORBIDDEN_KEY_SUFFIXES)


def _ensure_no_control_chars(value: str, field_name: str) -> str:
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        raise ValueError(f"{field_name} contains unsupported control characters")
    return value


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
    event_count: int = 0
    last_ingested_at: datetime | None = None


class SessionBehaviorLabelIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_key: str = Field(min_length=1, max_length=128)
    label: Literal["anomalous", "not_anomalous", "unlabeled"]

    @field_validator("session_key")
    @classmethod
    def validate_session_key(cls, value: str) -> str:
        if not value.strip() or any(ord(char) < 32 or ord(char) == 127 for char in value):
            raise ValueError("session_key must be nonblank and contain no control characters")
        return value


class SessionBehaviorLabelResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    dataset_id: UUID
    session_key: str
    label: Literal["anomalous", "not_anomalous", "unlabeled"]
    label_source: Literal["operator", "synthetic_fixture"]
    updated_at: datetime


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
    evidence_session_keys: list[str]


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


class ExternalAuthEventIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    external_event_id: str = Field(min_length=1, max_length=128)
    timestamp: EventTimestamp
    event_type: str = Field(min_length=1, max_length=100)
    outcome: Literal["failed", "successful"] | None = None
    source_ip: IPv4Address | IPv6Address | None = None
    username: str | None = Field(default=None, max_length=255)
    correlation_id: str | None = Field(default=None, max_length=128)
    source_id: str | None = Field(default=None, min_length=1, max_length=64)
    metadata: dict[str, str | int | float | bool | None] = Field(default_factory=dict)

    @field_validator("external_event_id", "event_type")
    @classmethod
    def validate_required_text(cls, value: str, info) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError(f"{info.field_name} must not be blank")
        _ensure_no_control_chars(stripped, info.field_name)
        if info.field_name == "event_type" and not EVENT_TYPE_RE.match(stripped):
            raise ValueError("event_type contains invalid characters")
        return stripped

    @field_validator("username", "correlation_id", "source_id")
    @classmethod
    def validate_optional_text(cls, value: str | None, info) -> str | None:
        if value is None:
            return None
        _ensure_no_control_chars(value, info.field_name)
        if info.field_name in ("correlation_id", "source_id") and not value.strip():
            raise ValueError(f"{info.field_name} must not be blank")
        return value.strip() if info.field_name in ("correlation_id", "source_id") else value

    @field_validator("source_ip")
    @classmethod
    def validate_source_ip(cls, value: IPv4Address | IPv6Address | None):
        if value is not None and getattr(value, "scope_id", None) is not None:
            raise ValueError("source_ip must not include a scope ID")
        return value

    @model_validator(mode="after")
    def validate_metadata_and_safety(self):
        if len(self.metadata) > 16:
            raise ValueError("metadata may contain at most 16 entries")
        for key, val in self.metadata.items():
            if not key or len(key) > 64:
                raise ValueError("metadata keys must be 1 to 64 characters")
            _ensure_no_control_chars(key, "metadata key")
            if is_forbidden_secret_key(key):
                raise ValueError("Authentication secrets must not be included in metadata")
            if isinstance(val, str):
                if len(val) > 256:
                    raise ValueError("metadata string values must be at most 256 characters")
                _ensure_no_control_chars(val, "metadata value")
        return self


class ExternalAuthBatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    events: list[ExternalAuthEventIn] = Field(min_length=1, max_length=100)


class ExternalAuthIngestItemResult(BaseModel):
    external_event_id: str
    event_id: UUID
    dataset_id: UUID
    source_id: str
    status: Literal["created", "duplicate"]
    occurred_at: datetime


class ExternalAuthBatchResponse(BaseModel):
    dataset_id: UUID
    source_id: str
    created_count: int
    duplicate_count: int
    items: list[ExternalAuthIngestItemResult]
