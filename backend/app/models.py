from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Boolean, CHAR, CheckConstraint, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Dataset(Base):
    __tablename__ = "datasets"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('synthetic', 'cowrie', 'external')",
            name="ck_dataset_source",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(120))
    source_type: Mapped[str] = mapped_column(String(20))
    description: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Event(Base):
    __tablename__ = "events"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    dataset_id: Mapped[UUID] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"))
    fingerprint: Mapped[str] = mapped_column(CHAR(64))
    session_key: Mapped[str] = mapped_column(String(128))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    event_type: Mapped[str] = mapped_column(String(100))
    source_ip: Mapped[str | None] = mapped_column(INET)
    username: Mapped[str | None] = mapped_column(String(255))
    simulated_success: Mapped[bool | None] = mapped_column(Boolean)
    details: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))

    __table_args__ = (
        UniqueConstraint("dataset_id", "fingerprint", name="uq_event_dataset_fingerprint"),
        Index("ix_event_recent", dataset_id, occurred_at.desc(), id.desc()),
        Index("ix_event_type_time", dataset_id, event_type, occurred_at.desc()),
        Index("ix_event_session", dataset_id, session_key),
        Index("ix_event_ip_time", dataset_id, source_ip, occurred_at.desc()),
    )


class SessionBehaviorLabel(Base):
    """One explicit annotation per dataset/session, never derived from predictions."""

    __tablename__ = "session_behavior_labels"
    __table_args__ = (
        CheckConstraint(
            "label IN ('anomalous', 'not_anomalous', 'unlabeled')",
            name="ck_session_behavior_label",
        ),
        CheckConstraint(
            "label_source IN ('operator', 'synthetic_fixture')",
            name="ck_session_behavior_label_source",
        ),
    )

    dataset_id: Mapped[UUID] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE"), primary_key=True,
    )
    session_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    label: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'unlabeled'"))
    label_source: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'operator'"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now(),
    )
