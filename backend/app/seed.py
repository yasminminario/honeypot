from datetime import datetime, timedelta, timezone
from hashlib import sha256
from uuid import uuid5

from sqlalchemy import tuple_, update
from sqlalchemy.dialects.postgresql import insert

from .dataset_sources import LEGACY_DATASET_ID, SYNTHETIC_DATASET_ID, initialize_source_datasets
from .db import engine
from .models import Dataset, Event


def seed():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    with engine().begin() as connection:
        initialize_source_datasets(connection)
        connection.execute(update(Dataset).where(
            Dataset.id == LEGACY_DATASET_ID, Dataset.source_type == "simulated",
        ).values(source_type="legacy"))
        records = []
        for index in range(120):
            key = f"synthetic-login-{index}"
            success = index % 8 == 7
            outcome = "success" if success else "failed"
            records.append(dict(
                id=uuid5(LEGACY_DATASET_ID, key), dataset_id=SYNTHETIC_DATASET_ID,
                fingerprint=sha256(key.encode()).hexdigest(),
                session_key=f"synthetic-{index // 8:02d}", occurred_at=start + timedelta(seconds=index),
                event_type=f"cowrie.login.{outcome}", source_ip=f"192.0.2.{1 + (index // 8) % 12}",
                username=("student", "labuser", "operator")[index % 3], simulated_success=success,
            ))
        # The old seed derived both identifiers from the fixture key. Preserve its event IDs.
        original_seed_keys = [(record["id"], record["fingerprint"]) for record in records]
        connection.execute(update(Event).where(
            Event.dataset_id == LEGACY_DATASET_ID,
            tuple_(Event.id, Event.fingerprint).in_(original_seed_keys),
        ).values(dataset_id=SYNTHETIC_DATASET_ID))
        connection.execute(insert(Event).values(records).on_conflict_do_nothing(
            constraint="uq_event_dataset_fingerprint",
        ))
    print("Synthetic and Cowrie datasets ready.")


if __name__ == "__main__":
    seed()
