"""Allow external integration datasets alongside synthetic and cowrie."""
from alembic import op
import sqlalchemy as sa

revision = "0004_external_dataset_source"
down_revision = "0003_restrict_dataset_sources"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("ck_dataset_source", "datasets", type_="check")
    op.create_check_constraint(
        "ck_dataset_source",
        "datasets",
        "source_type IN ('synthetic', 'cowrie', 'external')",
    )


def downgrade():
    if op.get_bind().scalar(
        sa.text("SELECT EXISTS (SELECT 1 FROM datasets WHERE source_type = 'external')")
    ):
        raise RuntimeError("Cannot downgrade while external integration datasets exist.")
    op.drop_constraint("ck_dataset_source", "datasets", type_="check")
    op.create_check_constraint(
        "ck_dataset_source",
        "datasets",
        "source_type IN ('synthetic', 'cowrie')",
    )
