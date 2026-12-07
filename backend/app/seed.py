from datetime import datetime, timedelta, timezone
from hashlib import sha256
from uuid import uuid5

from sqlalchemy.dialects.postgresql import insert

from .config import LAB_DATASET_ID
from .db import engine
from .models import Dataset, Event


def seed():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    with engine().begin() as connection:
        connection.execute(insert(Dataset).values(
            id=LAB_DATASET_ID, name="SSH Authentication Lab", source_type="simulated",
            description="Synthetic SSH authentication events and local Cowrie lab activity.",
            created_at=start,
        ).on_conflict_do_nothing(index_elements=["id"]))
        records = []
        for index in range(120):
            key = f"synthetic-login-{index}"
            success = index % 8 == 7
            outcome = "success" if success else "failed"
            records.append(dict(
                id=uuid5(LAB_DATASET_ID, key), dataset_id=LAB_DATASET_ID,
                fingerprint=sha256(key.encode()).hexdigest(),
                session_key=f"synthetic-{index // 8:02d}", occurred_at=start + timedelta(seconds=index),
                event_type=f"cowrie.login.{outcome}", source_ip=f"192.0.2.{1 + (index // 8) % 12}",
                username=("student", "labuser", "operator")[index % 3], simulated_success=success,
            ))
        connection.execute(insert(Event).values(records).on_conflict_do_nothing(
            constraint="uq_event_dataset_fingerprint",
        ))
    print("Synthetic dataset ready.")


if __name__ == "__main__":
    seed()
