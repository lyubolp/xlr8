"""CRUD routes for table metadata."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from xlr8.db import get_session
from xlr8.models.schemas import TableCreate, TableRead, TableUpdate
from xlr8.services import crud

router = APIRouter(prefix="/tables", tags=["tables"])

SessionDep = Annotated[Session, Depends(get_session)]


@router.post("", response_model=TableRead, status_code=status.HTTP_201_CREATED)
def create_table(body: TableCreate, session: SessionDep):
    """Create a table and its CSV file."""
    try:
        return crud.create_table(session, body.name, body.path)
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))


@router.get("", response_model=list[TableRead])
def list_tables(session: SessionDep):
    """List all tables."""
    return crud.list_tables(session)


@router.get("/{table_id}", response_model=TableRead)
def get_table(table_id: uuid.UUID, session: SessionDep):
    """Get one table."""
    table = crud.get_table(session, table_id)
    if table is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Table not found")
    return table


@router.patch("/{table_id}", response_model=TableRead)
def update_table(table_id: uuid.UUID, body: TableUpdate, session: SessionDep):
    """Rename a table."""
    table = crud.update_table_name(session, table_id, body.name)
    if table is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Table not found")
    return table


@router.delete("/{table_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_table(table_id: uuid.UUID, session: SessionDep):
    """Delete a table's record (the CSV file is kept)."""
    if not crud.delete_table(session, table_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Table not found")
