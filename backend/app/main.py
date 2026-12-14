from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .api import anomalies, auth, datasets, events, findings, integrations, reports, sessions, summary
from .db import database

app = FastAPI(title="CyberBee")
prefix = "/api/v1"
for module in (auth, datasets, events, findings, reports, sessions, summary, anomalies, integrations):
    app.include_router(module.router, prefix=prefix)


@app.exception_handler(RequestValidationError)
async def validation_error(_request: Request, _error: RequestValidationError):
    return JSONResponse({"detail": "Invalid request"}, status_code=422)


@app.exception_handler(SQLAlchemyError)
async def database_error(_request: Request, _error: SQLAlchemyError):
    return JSONResponse({"detail": "Database unavailable"}, status_code=503)


@app.get(f"{prefix}/health")
def health(db: Session = Depends(database)):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}
