import json

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import ValidationError
from sqlalchemy.orm import Session

from ..db import database
from ..schemas import (
    ExternalAuthBatchIn,
    ExternalAuthBatchResponse,
    ExternalAuthEventIn,
    ExternalAuthIngestItemResult,
)
from ..services.integrations import (
    IntegrationClient,
    authenticate_integration_client,
    check_raw_payload_for_secrets,
    ingest_external_events,
    max_payload_bytes,
    rate_limit_settings,
    rate_limiter,
    require_https_for_nonlocal,
)

router = APIRouter(prefix="/integrations")


async def _validated_json(request: Request) -> object:
    limit = max_payload_bytes()
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            if int(content_length) > limit:
                raise HTTPException(413, "Payload exceeds maximum allowed size")
        except ValueError:
            raise HTTPException(400, "Invalid Content-Length header")

    body = await request.body()
    if len(body) > limit:
        raise HTTPException(413, "Payload exceeds maximum allowed size")
    try:
        parsed = json.loads(body)
    except ValueError:
        raise HTTPException(422, "Invalid JSON payload")
    check_raw_payload_for_secrets(parsed)
    return parsed


def _authorized_client(request: Request) -> IntegrationClient:
    require_https_for_nonlocal(request)
    client = authenticate_integration_client(request)
    limit, window = rate_limit_settings()
    remote_ip = request.client.host if request.client else "unknown"
    rate_limiter.check((client.source_id, remote_ip), limit, window)
    return client


@router.post(
    "/auth-events",
    response_model=ExternalAuthIngestItemResult,
    responses={
        200: {"description": "Duplicate event already ingested"},
        201: {"description": "External authentication event ingested"},
        401: {"description": "Missing or invalid integration credentials"},
        403: {"description": "HTTPS required or unauthorized source"},
        413: {"description": "Payload exceeds maximum allowed size"},
        422: {"description": "Invalid event payload or forbidden secret field"},
        429: {"description": "Rate limit exceeded"},
    },
)
async def ingest_single_auth_event(
    request: Request,
    response: Response,
    client: IntegrationClient = Depends(_authorized_client),
    db: Session = Depends(database),
) -> ExternalAuthIngestItemResult:
    """Ingest and normalize a single external authentication telemetry event."""
    parsed = await _validated_json(request)
    try:
        event = ExternalAuthEventIn.model_validate(parsed)
    except ValidationError:
        raise HTTPException(422, "Invalid authentication event payload")

    batch = ingest_external_events(db, client, [event])
    item = batch.items[0]
    response.status_code = 201 if item.status == "created" else 200
    return item


@router.post(
    "/auth-events/batch",
    response_model=ExternalAuthBatchResponse,
    responses={
        200: {"description": "All events were already ingested"},
        201: {"description": "One or more events ingested"},
        401: {"description": "Missing or invalid integration credentials"},
        403: {"description": "HTTPS required or unauthorized source"},
        413: {"description": "Payload exceeds maximum allowed size"},
        422: {"description": "Invalid batch payload or forbidden secret field"},
        429: {"description": "Rate limit exceeded"},
    },
)
async def ingest_batch_auth_events(
    request: Request,
    response: Response,
    client: IntegrationClient = Depends(_authorized_client),
    db: Session = Depends(database),
) -> ExternalAuthBatchResponse:
    """Ingest and normalize a batch of up to 100 external authentication events."""
    parsed = await _validated_json(request)
    try:
        batch_in = ExternalAuthBatchIn.model_validate(parsed)
    except ValidationError:
        raise HTTPException(422, "Invalid authentication event batch payload")

    batch = ingest_external_events(db, client, batch_in.events)
    response.status_code = 201 if batch.created_count > 0 else 200
    return batch
