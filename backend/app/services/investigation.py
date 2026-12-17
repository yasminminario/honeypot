"""Shared evidence selection for Findings and PDF exports."""
from dataclasses import replace
from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from ..models import Dataset, Event
from .filters import EventFilterQuery
from .findings import FAILED_EVENT_TYPE, SUCCESS_EVENT_TYPE, evaluate_findings, summarize_findings

FINDING_SCOPE = (
    "Rules evaluate login evidence across the selected dataset. A finding is included when "
    "at least one of its evidence events matches all active filters. Time bounds are inclusive "
    "and apply to evidence timestamps. IP, username, event type and outcome match the evidence "
    "event. Other evidence may fall outside the filters, including outside the selected dates."
)
FINDING_LIMITATION = (
    "These findings are rule-based indicators from a controlled honeypot or synthetic fixtures. "
    "A simulated successful login represents emulated authentication. Findings do not establish "
    "a real-world compromise."
)
EXTERNAL_FINDING_SCOPE = (
    "Rules evaluate normalized external authentication evidence across the selected dataset. "
    "A finding is included when at least one of its evidence events matches all active filters. "
    "Time bounds are inclusive and apply to evidence timestamps."
)
EXTERNAL_FINDING_LIMITATION = (
    "These findings are rule-based indicators on external application authentication telemetry. "
    "Successful logins reflect real application outcomes rather than honeypot simulations. "
    "Suspicious patterns are indicators for investigation, not confirmed compromises."
)


def finding_guidance(source_type: str = "cowrie") -> tuple[str, str]:
    if source_type == "external":
        return EXTERNAL_FINDING_SCOPE, EXTERNAL_FINDING_LIMITATION
    return FINDING_SCOPE, FINDING_LIMITATION


def select_findings(
    db: Session,
    dataset_id: UUID,
    filters: EventFilterQuery,
    *,
    source_type: str | None = None,
):
    if source_type is None:
        dataset = db.get(Dataset, dataset_id)
        source_type = dataset.source_type if dataset is not None else "cowrie"

    outcome_filter = (
        Event.simulated_success.is_not(None)
        if source_type == "external"
        else Event.event_type.in_((FAILED_EVENT_TYPE, SUCCESS_EVENT_TYPE))
    )
    rows = db.execute(select(
        Event.id, Event.dataset_id, Event.occurred_at, Event.event_type, Event.session_key,
        Event.source_ip, Event.username, Event.simulated_success,
        and_(*filters.to_conditions(dataset_id)).label("matches_scope"),
    ).where(
        Event.dataset_id == dataset_id,
        outcome_filter,
    )).all()
    matching_ids = {row.id for row in rows if row.matches_scope}
    session_keys = {row.id: row.session_key for row in rows}
    findings = evaluate_findings(dataset_id, rows, source_type=source_type)
    return summarize_findings(dataset_id, tuple(
        replace(finding, evidence_session_keys=tuple(dict.fromkeys(
            session_keys[event_id] for event_id in finding.evidence_event_ids
        ))) for finding in findings.items
        if not matching_ids.isdisjoint(finding.evidence_event_ids)
    ))
