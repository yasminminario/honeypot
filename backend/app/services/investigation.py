"""Shared evidence selection for Findings and PDF exports."""
from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from ..models import Event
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


def select_findings(db: Session, dataset_id: UUID, filters: EventFilterQuery):
    rows = db.execute(select(
        Event.id, Event.dataset_id, Event.occurred_at, Event.event_type,
        Event.source_ip, Event.username, Event.simulated_success,
        and_(*filters.to_conditions(dataset_id)).label("matches_scope"),
    ).where(
        Event.dataset_id == dataset_id,
        Event.event_type.in_((FAILED_EVENT_TYPE, SUCCESS_EVENT_TYPE)),
    )).all()
    matching_ids = {row.id for row in rows if row.matches_scope}
    findings = evaluate_findings(dataset_id, rows)
    return summarize_findings(dataset_id, tuple(
        finding for finding in findings.items
        if not matching_ids.isdisjoint(finding.evidence_event_ids)
    ))
