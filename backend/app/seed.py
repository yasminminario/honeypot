from datetime import datetime, timedelta, timezone
from hashlib import sha256
from random import Random
from uuid import uuid5

from sqlalchemy.dialects.postgresql import insert

from .dataset_sources import SYNTHETIC_DATASET_ID, initialize_source_datasets
from .db import engine
from .models import Event, SessionBehaviorLabel


BEHAVIOR_DEMO_SESSIONS = 65
BEHAVIOR_DEMO_ANOMALIES = 10


def behavior_demo_events(start):
    """Append repeatable, varied authentication sessions for the analysis demo."""
    random = Random(621)
    for session_index in range(BEHAVIOR_DEMO_SESSIONS):
        session_key = f"behavior-demo-{session_index:02d}"
        started_at = start + timedelta(days=session_index + 1, hours=random.randrange(8, 18))
        # Keep labeled examples from both classes before later demo sessions.
        burst = session_index >= BEHAVIOR_DEMO_SESSIONS - BEHAVIOR_DEMO_ANOMALIES
        failures = random.randint(64, 80) if burst else random.randint(1, 5)
        successes = 0 if burst else random.randint(1, 3)
        for attempt in range(failures + successes):
            key = f"{session_key}-login-{attempt}"
            success = attempt >= failures
            yield dict(
                id=uuid5(SYNTHETIC_DATASET_ID, key), dataset_id=SYNTHETIC_DATASET_ID,
                fingerprint=sha256(key.encode()).hexdigest(), session_key=session_key,
                occurred_at=started_at + timedelta(seconds=attempt * (0.03 if burst else 12)),
                event_type="cowrie.login.success" if success else "cowrie.login.failed",
                source_ip=f"198.51.100.{1 + session_index}", username="demo-operator",
                simulated_success=success,
            )


def seed():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    with engine().begin() as connection:
        initialize_source_datasets(connection)
        records = []
        for index in range(120):
            key = f"synthetic-login-{index}"
            success = index % 8 == 7
            outcome = "success" if success else "failed"
            records.append(dict(
                id=uuid5(SYNTHETIC_DATASET_ID, key), dataset_id=SYNTHETIC_DATASET_ID,
                fingerprint=sha256(key.encode()).hexdigest(),
                session_key=f"synthetic-{index // 8:02d}", occurred_at=start + timedelta(seconds=index),
                event_type=f"cowrie.login.{outcome}", source_ip=f"192.0.2.{1 + (index // 8) % 12}",
                username=("student", "labuser", "operator")[index % 3], simulated_success=success,
            ))
        records.extend(behavior_demo_events(start))
        connection.execute(insert(Event).values(records).on_conflict_do_nothing(
            constraint="uq_event_dataset_fingerprint",
        ))
        labels = [
            {
                "dataset_id": SYNTHETIC_DATASET_ID,
                "session_key": f"behavior-demo-{index:02d}",
                "label": (
                    "anomalous"
                    if index >= BEHAVIOR_DEMO_SESSIONS - BEHAVIOR_DEMO_ANOMALIES
                    else "not_anomalous"
                ),
                "label_source": "synthetic_fixture",
            }
            for index in range(BEHAVIOR_DEMO_SESSIONS)
        ]
        connection.execute(insert(SessionBehaviorLabel).values(labels).on_conflict_do_nothing(
            index_elements=["dataset_id", "session_key"],
        ))
    print("Synthetic and Cowrie datasets ready.")


if __name__ == "__main__":
    seed()
