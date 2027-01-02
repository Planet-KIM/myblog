"""Health check: can this worker read the database?

``GET /healthz`` runs one small read through the same engine and connection pool
the pages use, so it fails in the situation that matters: the process is up but
its database reads are not working. The ``web`` service's container health check
(docker-compose.yml) calls it; a monitor outside the machine may call it too.

The response says only "ok" or "unavailable". Details go to the server log.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])

# A read of a real table (not just ``SELECT 1``), so the database file is actually read.
PROBE_QUERY = text("SELECT id FROM users LIMIT 1")
NO_STORE = {"Cache-Control": "no-store"}


def database_readable(db: Session) -> bool:
    """Tell whether a small read of the database succeeds.

    Args:
        db: A session from the app's own engine.

    Returns:
        True when the probe query ran; False when the database raised. The
        error is logged as one warning line.
    """
    try:
        db.execute(PROBE_QUERY).first()
    except SQLAlchemyError as exc:
        logger.warning("health check: database read failed: %s", str(exc).splitlines()[0])
        return False
    return True


@router.get("/healthz", include_in_schema=False)
def healthz(db: Session = Depends(get_db)) -> JSONResponse:
    """Report whether this worker can read the database.

    Args:
        db: Database session for this request.

    Returns:
        200 ``{"status": "ok"}`` when the read worked, 503
        ``{"status": "unavailable"}`` when it did not. Never cached.
    """
    if database_readable(db):
        return JSONResponse({"status": "ok"}, headers=NO_STORE)
    return JSONResponse({"status": "unavailable"}, status_code=503, headers=NO_STORE)
