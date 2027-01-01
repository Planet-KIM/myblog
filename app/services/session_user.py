"""Look up the logged-in user outside a route, where ``Depends`` is not available.

Error pages are rendered by exception handlers, which get only the request.
Without the user the shared menu in ``base.html`` shows its logged-out form
("로그인 / 시작하기") to someone who is logged in.
"""
from __future__ import annotations

import logging
from typing import Optional

from fastapi import Request
from sqlalchemy.exc import SQLAlchemyError

from app import models
from app.database import SessionLocal

logger = logging.getLogger(__name__)


def load_session_user(request: Request) -> Optional[models.User]:
    """Return the user named by the request's session, if any.

    Never raises: an error page must still render when the session is missing
    or the database cannot be read.

    Args:
        request: The current request.

    Returns:
        The user, detached from its database session (column values stay
        readable), or ``None`` when nobody is logged in or the lookup failed.
    """
    user_id = (request.scope.get("session") or {}).get("user_id")
    if not user_id:
        return None
    db = SessionLocal()
    try:
        user = db.query(models.User).filter(models.User.id == user_id).first()
        if user is not None:
            db.expunge(user)
        return user
    except SQLAlchemyError:
        logger.warning("could not load the session user for an error page", exc_info=True)
        return None
    finally:
        db.close()
