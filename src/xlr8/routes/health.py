"""Health check for load balancers and other services."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from xlr8.db import get_session
from xlr8.models.models import Table

router = APIRouter(prefix="/health", tags=["health"])

SessionDep = Annotated[Session, Depends(get_session)]


@router.get("")
def health(session: SessionDep) -> dict[str, str]:
    """Return ok if the database is reachable and migrated, else 503."""
    try:
        session.execute(select(Table.id).limit(1))
    except SQLAlchemyError as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, f"database: {e}")
    return {"status": "ok"}
