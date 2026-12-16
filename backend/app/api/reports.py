from uuid import UUID
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import operator
from ..db import database
from ..models import Dataset, Event
from ..services.anomalies import analysis_jobs
from ..services.filters import EventFilterQuery, event_filter_params
from ..services.investigation import select_findings
from ..services.reports import generate_csv, generate_pdf
router = APIRouter(
    prefix="/datasets/{dataset_id}/export",
    dependencies=[Depends(operator)],
)


@router.get(
    "",
    responses={
        400: {"description": "Invalid filters"},
        401: {"description": "Unauthorized"},
        404: {"description": "Dataset not found"},
        422: {"description": "Invalid query parameters"},
    },
)
def export_report(
    dataset_id: UUID,
    format: Literal["csv", "pdf"],
    filters: EventFilterQuery = Depends(event_filter_params),
    db: Session = Depends(database),
) -> Response:
    conditions = filters.to_conditions(dataset_id)
    db.connection(
        execution_options={"isolation_level": "REPEATABLE READ"}
    )

    dataset = db.get(Dataset, dataset_id)

    if dataset is None:
        raise HTTPException(404, "Dataset not found")

    events = db.execute(
        select(
            Event.id,
            Event.dataset_id,
            Event.session_key,
            Event.occurred_at,
            Event.event_type,
            Event.source_ip,
            Event.username,
            Event.simulated_success,
        )
        .where(*conditions)
        .order_by(Event.occurred_at.asc(), Event.id.asc())
    ).all()
    if format == "csv":
        content = generate_csv(events)
        media_type = "text/csv; charset=utf-8"
    else:
        findings = select_findings(db, dataset_id, filters, source_type=dataset.source_type)
        content = generate_pdf(dataset, events, filters, findings, analysis_jobs.get(dataset_id))
        media_type = "application/pdf"

    filename = f"cyberbee-{dataset_id}.{format}"

    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
