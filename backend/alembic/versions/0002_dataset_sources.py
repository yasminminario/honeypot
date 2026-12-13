"""Extend the dataset source constraint without changing existing records."""
from alembic import op
import sqlalchemy as sa

revision = "0002_dataset_sources"
down_revision = "0001_foundation"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("ck_dataset_source", "datasets", type_="check")
    op.create_check_constraint(
        "ck_dataset_source", "datasets",
        "source_type IN ('simulated', 'imported', 'synthetic', 'cowrie', 'legacy')",
    )


def downgrade():
    # A downgrade would otherwise either discard or mislabel the new provenance.
    if op.get_bind().scalar(sa.text(
        "SELECT EXISTS (SELECT 1 FROM datasets "
        "WHERE source_type NOT IN ('simulated', 'imported'))"
    )):
        raise RuntimeError("Cannot downgrade while datasets use the new source categories.")
    op.drop_constraint("ck_dataset_source", "datasets", type_="check")
    op.create_check_constraint(
        "ck_dataset_source", "datasets", "source_type IN ('simulated', 'imported')",
    )
