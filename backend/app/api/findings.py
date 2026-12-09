from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import operator
from ..db import database
from ..models import Dataset, Event
from ..schemas import FindingsResponse
from ..services.filters import EventFilterQuery, event_filter_params
from ..services.findings import evaluate_findings

router = APIRouter(prefix="/datasets/{dataset_id}/findings", dependencies=[Depends(operator)])


@router.get(
    "",
    response_model=FindingsResponse,
    responses={
        400: {"description": "Reversed time range or scoped IPv6 address"},
        404: {"description": "Dataset not found"},
    },
)
def findings(
    dataset_id: UUID,
    filters: EventFilterQuery = Depends(event_filter_params),
    db: Session = Depends(database),
) -> FindingsResponse:
    """Calculate deterministic findings on the dataset's authorized filtered event set."""
    conditions = filters.to_conditions(dataset_id)

    db.connection(execution_options={"isolation_level": "REPEATABLE READ"})
    if db.get(Dataset, dataset_id) is None:
        raise HTTPException(404, "Dataset not found")

    rows = db.execute(
        select(
            Event.id,
            Event.dataset_id,
            Event.occurred_at,
            Event.event_type,
            Event.source_ip,
            Event.username,
            Event.simulated_success,
        )
        .where(*conditions)
        .order_by(Event.occurred_at.asc(), Event.id.asc())
    ).all()
    return evaluate_findings(dataset_id, rows)
