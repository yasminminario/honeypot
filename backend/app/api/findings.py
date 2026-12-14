from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..auth import operator
from ..db import database
from ..models import Dataset
from ..schemas import FindingsResponse
from ..services.filters import EventFilterQuery, event_filter_params
from ..services.findings import rules_for_source
from ..services.investigation import finding_guidance, select_findings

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
    """Select findings whose complete evidence includes a matching event."""
    filters.validate()

    db.connection(execution_options={"isolation_level": "REPEATABLE READ"})
    dataset = db.get(Dataset, dataset_id)
    if dataset is None:
        raise HTTPException(404, "Dataset not found")

    report = select_findings(db, dataset_id, filters, source_type=dataset.source_type)
    scope_description, limitations = finding_guidance(dataset.source_type)
    return FindingsResponse(
        dataset_id=report.dataset_id,
        items=report.items,
        total=report.total,
        summary=report.summary,
        rules=rules_for_source(dataset.source_type),
        scope_description=scope_description,
        limitations=limitations,
    )
