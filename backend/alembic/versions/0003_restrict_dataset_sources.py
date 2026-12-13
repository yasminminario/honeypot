"""Restrict datasets to the two supported ingestion sources."""
from alembic import op

revision = "0003_restrict_dataset_sources"
down_revision = "0002_dataset_sources"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM datasets WHERE source_type NOT IN ('synthetic', 'cowrie')
            ) THEN
                RAISE EXCEPTION 'Unsupported dataset sources exist. Review their data before upgrading; no records were changed.';
            END IF;
        END;
        $$
    """)
    op.drop_constraint("ck_dataset_source", "datasets", type_="check")
    op.create_check_constraint(
        "ck_dataset_source", "datasets", "source_type IN ('synthetic', 'cowrie')",
    )


def downgrade():
    op.drop_constraint("ck_dataset_source", "datasets", type_="check")
    op.create_check_constraint(
        "ck_dataset_source", "datasets",
        "source_type IN ('simulated', 'imported', 'synthetic', 'cowrie', 'legacy')",
    )
