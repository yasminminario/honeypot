"""Shared insert semantics for dataset-scoped event fingerprints."""
from sqlalchemy.dialects.postgresql import insert

from ..models import Event


def insert_event_once(dataset_id, record):
    return insert(Event).values(dataset_id=dataset_id, **record).on_conflict_do_nothing(
        constraint="uq_event_dataset_fingerprint",
    )
