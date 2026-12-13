from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from .models import Dataset

LEGACY_DATASET_ID = UUID("a039522a-98d9-4ad3-98ca-17c8fc523c82")
SYNTHETIC_DATASET_ID = UUID("5d5c596f-e689-47c6-961a-c23471f7da41")
COWRIE_DATASET_ID = UUID("cf74725d-43e0-448a-8d0e-f06a0dbfa5c9")


def require_dataset_source(connection, dataset_id, source_type):
    actual = connection.scalar(select(Dataset.source_type).where(Dataset.id == dataset_id))
    if actual != source_type:
        raise RuntimeError(
            f"Dataset {dataset_id} must have source '{source_type}'. "
            "Run migrations and the CyberBee seed, and check reserved dataset metadata."
        )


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
