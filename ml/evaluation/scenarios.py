"""Synthetic, explicitly labeled session scenarios; labels are not attack ground truth."""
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
    label: str
    group_id: str
    events: tuple[NormalizedEvent, ...]


def generate(seed: int, group_count: int = 30, sessions_per_group: int = 10) -> list[Scenario]:
    random = Random(seed)
    scenarios = []
    for group_index in range(group_count):
        group_id = f"campaign-{group_index:02d}"
        for session_index in range(sessions_per_group):
            pattern = (
                "routine", "routine", "routine", "routine", "legitimate_high_frequency",
                "routine", "high_rate_failure_burst", "subtle_failure_pattern",
                "short_failure_sequence", "routine",
            )[session_index % 10]
            started = datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(
                days=group_index, hours=random.randrange(8, 20), minutes=random.randrange(60),
            )
            failed, successful = random.randint(0, 5), random.randint(1, 3)
            spacing = random.uniform(3, 25)

            if pattern == "legitimate_high_frequency":
                failed, successful, spacing = random.randint(0, 2), random.randint(40, 80), random.uniform(0.002, 0.02)
            elif pattern == "high_rate_failure_burst":
                failed, successful, spacing = random.randint(60, 66), 0, random.uniform(0.0007, 0.002)
            elif pattern == "subtle_failure_pattern":
                failed, successful, spacing = random.randint(7, 10), 0, random.uniform(2, 5)
            elif pattern == "short_failure_sequence":
                failed, successful, spacing = random.randint(2, 4), 0, random.uniform(0.4, 2)

            key = f"{group_id}-session-{session_index:02d}"
            if group_index == group_count - 1 and session_index == 6:
                pattern = "high_rate_66_failures_in_60ms"
                failed, successful, spacing = 66, 0, 0.06 / 65
            events = tuple(
                NormalizedEvent(
                    uuid5(DATASET, f"{key}/{attempt}"), DATASET,
                    started + timedelta(seconds=attempt * spacing),
                    SUCCESS_EVENT_TYPE if attempt >= failed else FAILED_EVENT_TYPE,
                    f"192.0.2.{1 + group_index % 20}", f"evaluation-{group_index % 12}", attempt >= failed,
                )
                for attempt in range(failed + successful)
            )
            behavior = SessionBehavior(key, started, events[-1].occurred_at, failed, successful)
            label = "anomalous" if pattern in (
                "high_rate_failure_burst", "high_rate_66_failures_in_60ms", "subtle_failure_pattern",
            ) else "not_anomalous"
            scenarios.append(Scenario(behavior, pattern, label, group_id, events))
    return scenarios


def chronological_group_split(scenarios: list[Scenario]):
    groups: dict[str, list[Scenario]] = {}
    for row in scenarios:
        groups.setdefault(row.group_id, []).append(row)
    ordered_groups = sorted(
        groups.values(),
        key=lambda rows: min(row.behavior.started_at for row in rows),
    )
    train_end = len(ordered_groups) * 3 // 5
    validation_end = len(ordered_groups) * 4 // 5
    partitions = (
        [row for group in ordered_groups[:train_end] for row in group],
        [row for group in ordered_groups[train_end:validation_end] for row in group],
        [row for group in ordered_groups[validation_end:] for row in group],
    )
    return partitions
