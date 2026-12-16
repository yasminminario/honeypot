from uuid import UUID, uuid5

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from .models import Dataset

SYNTHETIC_DATASET_ID = UUID("5d5c596f-e689-47c6-961a-c23471f7da41")
COWRIE_DATASET_ID = UUID("cf74725d-43e0-448a-8d0e-f06a0dbfa5c9")
EXTERNAL_DATASET_NAMESPACE = UUID("8b7d4c2e-6d93-4e82-9a41-3f2b8a4e91c0")


def external_dataset_id(source_id: str) -> UUID:
    """Derive a deterministic dataset UUID for an approved external integration source."""
    return uuid5(EXTERNAL_DATASET_NAMESPACE, source_id)


def require_dataset_source(connection, dataset_id, source_type):
    actual = connection.scalar(select(Dataset.source_type).where(Dataset.id == dataset_id))
    if actual != source_type:
        raise RuntimeError(
            f"Dataset {dataset_id} must have source '{source_type}'. "
            "Run migrations and the CyberBee seed, and check reserved dataset metadata."
        )


def ensure_external_dataset(
    connection,
    source_id: str,
    dataset_name: str,
    description: str | None = None,
) -> UUID:
    """Create or verify the isolated dataset assigned to an external integration source."""
    dataset_id = external_dataset_id(source_id)
    record = {
        "id": dataset_id,
        "name": dataset_name[:120],
        "source_type": "external",
        "description": description
        or f"External authentication telemetry ingested from approved source '{source_id}'.",
    }
    connection.execute(insert(Dataset).values(record).on_conflict_do_nothing(index_elements=["id"]))
    require_dataset_source(connection, dataset_id, "external")
    return dataset_id


def initialize_source_datasets(connection):
    records = [
        {
            "id": SYNTHETIC_DATASET_ID, "name": "Synthetic Demo Data", "source_type": "synthetic",
            "description": "Deterministic generated fixtures for demonstrations and rule tests.",
        },
        {
            "id": COWRIE_DATASET_ID, "name": "Cowrie Captured Events", "source_type": "cowrie",
            "description": "Events observed by the isolated SSH lab. Successful authentication is simulated.",
        },
    ]
    connection.execute(insert(Dataset).values(records).on_conflict_do_nothing(index_elements=["id"]))
    for record in records:
        require_dataset_source(connection, record["id"], record["source_type"])
