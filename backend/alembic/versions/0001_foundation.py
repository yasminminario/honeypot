"""Create datasets and events."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001_foundation"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "datasets",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("source_type", sa.String(20), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("source_type IN ('simulated', 'imported')", name="ck_dataset_source"),
    )
    op.create_table(
        "events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("dataset_id", sa.Uuid(), sa.ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("fingerprint", sa.CHAR(64), nullable=False),
        sa.Column("session_key", sa.String(128), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("event_type", sa.String(100), nullable=False),
        sa.Column("source_ip", postgresql.INET()),
        sa.Column("username", sa.String(255)),
        sa.Column("simulated_success", sa.Boolean()),
        sa.Column("details", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.UniqueConstraint("dataset_id", "fingerprint", name="uq_event_dataset_fingerprint"),
    )
    op.create_index("ix_event_recent", "events", ["dataset_id", sa.text("occurred_at DESC"), sa.text("id DESC")])
    op.create_index("ix_event_type_time", "events", ["dataset_id", "event_type", sa.text("occurred_at DESC")])
    op.create_index("ix_event_session", "events", ["dataset_id", "session_key"])
    op.create_index("ix_event_ip_time", "events", ["dataset_id", "source_ip", sa.text("occurred_at DESC")])


def downgrade():
    op.drop_table("events")
    op.drop_table("datasets")
