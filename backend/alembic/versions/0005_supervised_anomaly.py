"""Store one explicit supervised label per dataset session."""
from alembic import op
import sqlalchemy as sa

revision = "0005_supervised_anomaly"
down_revision = "0004_external_dataset_source"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "session_behavior_labels",
        sa.Column("dataset_id", sa.Uuid(), sa.ForeignKey("datasets.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("session_key", sa.String(128), primary_key=True),
        sa.Column("label", sa.String(20), nullable=False, server_default=sa.text("'unlabeled'")),
        sa.Column("label_source", sa.String(20), nullable=False, server_default=sa.text("'operator'")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "label IN ('anomalous', 'not_anomalous', 'unlabeled')", name="ck_session_behavior_label",
        ),
        sa.CheckConstraint(
            "label_source IN ('operator', 'synthetic_fixture')",
            name="ck_session_behavior_label_source",
        ),
    )
    op.create_index("ix_session_behavior_label_label", "session_behavior_labels", ["dataset_id", "label"])


def downgrade():
    op.drop_index("ix_session_behavior_label_label", table_name="session_behavior_labels")
    op.drop_table("session_behavior_labels")
