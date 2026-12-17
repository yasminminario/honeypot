from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from ipaddress import ip_address
from typing import Any, Iterable, Literal, Sequence
from uuid import UUID

FAILED_EVENT_TYPE = "cowrie.login.failed"
SUCCESS_EVENT_TYPE = "cowrie.login.success"

F01_WINDOW = timedelta(minutes=5)
F01_THRESHOLD = 5
F02_WINDOW = timedelta(minutes=10)
F02_THRESHOLD = 5
F03_WINDOW = timedelta(minutes=10)
F03_FAILED_THRESHOLD = 3

F03_TITLE = "Simulated SSH login success after repeated failures"
EXTERNAL_F03_TITLE = "Successful authentication after repeated failures"

SIMULATED_SUCCESS_LABEL = (
    "Honeypot simulated login success (no real shell or dashboard access granted)"
)
EXTERNAL_AUTH_SUCCESS_LABEL = (
    "External application authentication success (suspicious sequence indicator, "
    "not a honeypot simulation or confirmed compromise)"
)
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)

RuleId = Literal["F-01", "F-02", "F-03"]
Severity = Literal["low", "medium", "high"]
GroupingField = Literal["source_ip", "username"]


@dataclass(frozen=True)
class NormalizedEvent:
    """Safe, normalized telemetry view used for deterministic rule evaluation."""

    id: UUID
    dataset_id: UUID
    occurred_at: datetime
    event_type: str
    source_ip: str | None
    username: str | None
    simulated_success: bool | None


@dataclass(frozen=True)
class FailureBurstRule:
    rule: Literal["F-01", "F-02"]
    title: str
    severity: Literal["low", "medium"]
    grouping_field: GroupingField
    window: timedelta
    threshold: int


FAILURE_BURST_RULES: tuple[FailureBurstRule, ...] = (
    FailureBurstRule(
        rule="F-01",
        title="Repeated failed SSH logins by source IP",
        severity="medium",
        grouping_field="source_ip",
        window=F01_WINDOW,
        threshold=F01_THRESHOLD,
    ),
    FailureBurstRule(
        rule="F-02",
        title="Repeated failed SSH logins by username",
        severity="low",
        grouping_field="username",
        window=F02_WINDOW,
        threshold=F02_THRESHOLD,
    ),
)


@dataclass(frozen=True)
class RuleDescription:
    id: RuleId
    title: str
    severity: Severity
    description: str


RULE_DESCRIPTIONS = tuple(
    RuleDescription(
        spec.rule, spec.title, spec.severity,
        f"At least {spec.threshold} failed logins "
        f"{'from the same IP' if spec.grouping_field == 'source_ip' else 'targeting the same username'} "
        f"within {spec.window // timedelta(minutes=1)} minutes.",
    )
    for spec in FAILURE_BURST_RULES
) + (
    RuleDescription(
        "F-03", F03_TITLE, "high",
        f"A simulated successful login following at least {F03_FAILED_THRESHOLD} failed "
        f"attempts from the same IP within {F03_WINDOW // timedelta(minutes=1)} minutes.",
    ),
)

EXTERNAL_RULE_DESCRIPTIONS = (
    RuleDescription(
        "F-01",
        "Repeated failed authentication attempts by source IP",
        "medium",
        f"At least {F01_THRESHOLD} failed authentication attempts from the same IP "
        f"within {F01_WINDOW // timedelta(minutes=1)} minutes.",
    ),
    RuleDescription(
        "F-02",
        "Repeated failed authentication attempts by username",
        "low",
        f"At least {F02_THRESHOLD} failed authentication attempts targeting the same username "
        f"within {F02_WINDOW // timedelta(minutes=1)} minutes.",
    ),
    RuleDescription(
        "F-03",
        EXTERNAL_F03_TITLE,
        "high",
        f"An external application authentication success following at least {F03_FAILED_THRESHOLD} "
        f"failed attempts from the same IP within {F03_WINDOW // timedelta(minutes=1)} minutes "
        "(indicator only, not a confirmed compromise).",
    ),
)


def rules_for_source(source_type: str = "cowrie") -> tuple[RuleDescription, ...]:
    return EXTERNAL_RULE_DESCRIPTIONS if source_type == "external" else RULE_DESCRIPTIONS


@dataclass(frozen=True)
class FindingRecord:
    """Single deterministic, evidence-backed security finding."""

    rule: RuleId
    title: str
    severity: Severity
    dataset_id: UUID
    grouping_field: GroupingField
    grouping_value: str
    window_start: datetime
    window_end: datetime
    event_count: int
    failed_attempt_count: int
    simulated_success_count: int
    simulated_success_label: str | None
    description: str
    evidence_event_ids: tuple[UUID, ...]
    evidence_session_keys: tuple[str, ...] = ()


@dataclass(frozen=True)
class FindingsSummaryRecord:
    total: int
    by_rule: dict[str, int]
    by_severity: dict[str, int]


@dataclass(frozen=True)
class FindingsReport:
    dataset_id: UUID
    items: tuple[FindingRecord, ...]
    total: int
    summary: FindingsSummaryRecord


def _to_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _canonical_ip(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return str(ip_address(text))
    except ValueError:
        return text


def _is_failed_login(event: NormalizedEvent, source_type: str = "cowrie") -> bool:
    if source_type == "external":
        return event.simulated_success is False
    return event.event_type == FAILED_EVENT_TYPE and event.simulated_success is False


def _is_simulated_success(event: NormalizedEvent, source_type: str = "cowrie") -> bool:
    if source_type == "external":
        return event.simulated_success is True
    return event.event_type == SUCCESS_EVENT_TYPE and event.simulated_success is True


def _normalize_event(raw: Any) -> NormalizedEvent:
    return NormalizedEvent(
        id=raw.id,
        dataset_id=raw.dataset_id,
        occurred_at=_to_utc(raw.occurred_at),
        event_type=raw.event_type,
        source_ip=_canonical_ip(raw.source_ip),
        username=raw.username if raw.username else None,
        simulated_success=raw.simulated_success,
    )


def _detect_failure_bursts(
    dataset_id: UUID,
    grouped_failures: dict[str, list[NormalizedEvent]],
    spec: FailureBurstRule,
    source_type: str = "cowrie",
) -> list[FindingRecord]:
    findings: list[FindingRecord] = []
    window_minutes = int(spec.window.total_seconds() // 60)
    is_external = source_type == "external"
    rule_title = (
        f"Repeated failed authentication attempts by {'source IP' if spec.grouping_field == 'source_ip' else 'username'}"
        if is_external
        else spec.title
    )
    event_phrase = "failed authentication events" if is_external else "failed SSH login events"

    for grouping_value, events in grouped_failures.items():
        if len(events) < spec.threshold:
            continue
        # Merge overlapping qualifying rolling windows so one burst emits one finding.
        spans: list[tuple[int, int]] = []
        for start in range(len(events) - spec.threshold + 1):
            end = start + spec.threshold - 1
            if events[end].occurred_at - events[start].occurred_at <= spec.window:
                if spans and start <= spans[-1][1]:
                    spans[-1] = (spans[-1][0], max(spans[-1][1], end))
                else:
                    spans.append((start, end))

        for start, end in spans:
            matched = events[start : end + 1]
            findings.append(
                FindingRecord(
                    rule=spec.rule,
                    title=rule_title,
                    severity=spec.severity,
                    dataset_id=dataset_id,
                    grouping_field=spec.grouping_field,
                    grouping_value=grouping_value,
                    window_start=matched[0].occurred_at,
                    window_end=matched[-1].occurred_at,
                    event_count=len(matched),
                    failed_attempt_count=len(matched),
                    simulated_success_count=0,
                    simulated_success_label=None,
                    description=(
                        f"Episode evidence includes {len(matched)} {event_phrase} for "
                        f"{spec.grouping_field} '{grouping_value}'. It combines qualifying rolling "
                        f"windows of up to {window_minutes} minutes with at least "
                        f"{spec.threshold} failures per window."
                    ),
                    evidence_event_ids=tuple(event.id for event in matched),
                )
            )
    return findings


def _detect_success_after_failures(
    dataset_id: UUID,
    events_by_ip: dict[str, list[NormalizedEvent]],
    source_type: str = "cowrie",
) -> list[FindingRecord]:
    findings: list[FindingRecord] = []
    is_external = source_type == "external"

    for source_ip, events in events_by_ip.items():
        failed = [event for event in events if _is_failed_login(event, source_type)]
        successes = [event for event in events if _is_simulated_success(event, source_type)]
        if len(failed) < F03_FAILED_THRESHOLD or not successes:
            continue

        merged_windows: list[dict[str, Any]] = []
        for success_event in successes:
            cutoff = success_event.occurred_at - F03_WINDOW
            prior_failures = [
                event
                for event in failed
                if cutoff <= event.occurred_at < success_event.occurred_at
            ]
            if len(prior_failures) < F03_FAILED_THRESHOLD:
                continue

            window_start = prior_failures[0].occurred_at
            window_end = success_event.occurred_at
            if merged_windows and window_start <= merged_windows[-1]["window_end"]:
                current = merged_windows[-1]
                current["window_end"] = max(current["window_end"], window_end)
                for event in (*prior_failures, success_event):
                    current["events"][event.id] = event
            else:
                merged_windows.append(
                    {
                        "window_start": window_start,
                        "window_end": window_end,
                        "events": {event.id: event for event in (*prior_failures, success_event)},
                    }
                )

        for window in merged_windows:
            matched: Sequence[NormalizedEvent] = sorted(
                window["events"].values(),
                key=lambda event: (event.occurred_at, str(event.id)),
            )
            failed_count = sum(1 for event in matched if _is_failed_login(event, source_type))
            success_count = sum(1 for event in matched if _is_simulated_success(event, source_type))
            window_minutes = F03_WINDOW // timedelta(minutes=1)
            if is_external:
                title = EXTERNAL_F03_TITLE
                label = EXTERNAL_AUTH_SUCCESS_LABEL
                description = (
                    f"External authentication indicator: episode evidence includes {failed_count} "
                    f"failed attempt(s) and {success_count} successful authentication event(s) from "
                    f"{source_ip}. Each counted success follows at least {F03_FAILED_THRESHOLD} "
                    f"failures within the preceding {window_minutes} minutes (indicator only, not a "
                    "confirmed compromise)."
                )
            else:
                title = F03_TITLE
                label = SIMULATED_SUCCESS_LABEL
                description = (
                    f"Honeypot simulation alert: episode evidence includes {failed_count} "
                    f"failed SSH login attempt(s) and {success_count} simulated login "
                    f"success(es) from {source_ip}. Each counted simulated success follows "
                    f"at least {F03_FAILED_THRESHOLD} failures within the preceding "
                    f"{window_minutes} minutes."
                )
            findings.append(
                FindingRecord(
                    rule="F-03",
                    title=title,
                    severity="high",
                    dataset_id=dataset_id,
                    grouping_field="source_ip",
                    grouping_value=source_ip,
                    window_start=matched[0].occurred_at,
                    window_end=matched[-1].occurred_at,
                    event_count=len(matched),
                    failed_attempt_count=failed_count,
                    simulated_success_count=success_count,
                    simulated_success_label=label,
                    description=description,
                    evidence_event_ids=tuple(event.id for event in matched),
                )
            )
    return findings


def evaluate_findings(
    dataset_id: UUID,
    events: Iterable[Any],
    *,
    source_type: str = "cowrie",
) -> FindingsReport:
    """Compute deduplicated, deterministic findings for a single dataset's filtered events."""
    scoped = sorted(
        (
            normalized
            for raw in events
            if (normalized := _normalize_event(raw)).dataset_id == dataset_id
        ),
        key=lambda event: (event.occurred_at, str(event.id)),
    )

    failures_by_group: dict[GroupingField, dict[str, list[NormalizedEvent]]] = {
        "source_ip": defaultdict(list),
        "username": defaultdict(list),
    }
    events_by_ip: dict[str, list[NormalizedEvent]] = defaultdict(list)

    for event in scoped:
        if event.source_ip is not None:
            events_by_ip[event.source_ip].append(event)
            if _is_failed_login(event, source_type):
                failures_by_group["source_ip"][event.source_ip].append(event)
        if event.username is not None and _is_failed_login(event, source_type):
            failures_by_group["username"][event.username].append(event)

    raw_findings: list[FindingRecord] = []
    for spec in FAILURE_BURST_RULES:
        raw_findings.extend(
            _detect_failure_bursts(dataset_id, failures_by_group[spec.grouping_field], spec, source_type)
        )
    raw_findings.extend(_detect_success_after_failures(dataset_id, events_by_ip, source_type))

    # Enforce §10.2 deduplication key: (rule, dataset_id, grouping_value, window_start).
    deduplicated: dict[tuple[str, UUID, str, datetime], FindingRecord] = {}
    for finding in raw_findings:
        key = (finding.rule, finding.dataset_id, finding.grouping_value, finding.window_start)
        deduplicated.setdefault(key, finding)

    ordered = tuple(
        sorted(
            deduplicated.values(),
            key=lambda f: (
                -(f.window_end - EPOCH),
                -(f.window_start - EPOCH),
                f.rule,
                f.grouping_value,
            ),
        )
    )

    return summarize_findings(dataset_id, ordered)


def summarize_findings(dataset_id: UUID, ordered: tuple[FindingRecord, ...]) -> FindingsReport:
    by_rule = {"F-01": 0, "F-02": 0, "F-03": 0}
    by_severity = {"high": 0, "medium": 0, "low": 0}
    for finding in ordered:
        by_rule[finding.rule] += 1
        by_severity[finding.severity] += 1

    return FindingsReport(
        dataset_id=dataset_id,
        items=ordered,
        total=len(ordered),
        summary=FindingsSummaryRecord(total=len(ordered), by_rule=by_rule, by_severity=by_severity),
    )
