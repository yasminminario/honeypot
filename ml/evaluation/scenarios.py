"""Reproducible, labeled sessions independent of the application seed."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from random import Random
from uuid import UUID, uuid5

from backend.app.services.anomalies import SessionBehavior
from backend.app.services.findings import FAILED_EVENT_TYPE, SUCCESS_EVENT_TYPE, NormalizedEvent

DATASET = UUID("3035e55b-971c-4654-9a58-267c694f8b25")


@dataclass(frozen=True)
class Scenario:
    behavior: SessionBehavior
    pattern: str
    events: tuple[NormalizedEvent, ...]


def generate(seed: int) -> list[Scenario]:
    random = Random(seed)
    scenarios = []
    for index in range(120):
        pattern = "ordinary" if index < 106 else "burst" if index < 113 else "short_failure_sequence"
        started = datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(
            days=index, hours=random.randrange(8, 20), minutes=random.randrange(60),
        )
        failed, successful = random.randint(0, 4), random.randint(1, 3)
        spacing = random.uniform(3, 25)
        if pattern == "burst":
            failed, successful, spacing = random.randint(40, 100), 0, random.uniform(0.02, 0.1)
        elif pattern == "short_failure_sequence":
            failed, successful, spacing = random.randint(2, 4), 0, random.uniform(0.4, 2)

        key = f"scenario-{index}"
        events = tuple(
            NormalizedEvent(
                uuid5(DATASET, f"{key}/{attempt}"), DATASET,
                started + timedelta(seconds=attempt * spacing),
                SUCCESS_EVENT_TYPE if attempt >= failed else FAILED_EVENT_TYPE,
                f"192.0.2.{1 + index % 20}", f"evaluation-{index % 12}", attempt >= failed,
            )
            for attempt in range(failed + successful)
        )
        behavior = SessionBehavior(key, started, events[-1].occurred_at, failed, successful)
        scenarios.append(Scenario(behavior, pattern, events))
    return scenarios
