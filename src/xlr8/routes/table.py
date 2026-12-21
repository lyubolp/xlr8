"""Routes operating on a single table's contents."""

import uuid
from collections.abc import Callable
from typing import Annotated

import polars as pl
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from xlr8.db import get_session
from xlr8.models.models import Table
from xlr8.models.schemas import (
    CellSet,
    Column,
    ColumnAdd,
    ColumnDelete,
    ColumnType,
    ColumnUpdate,
    EnumSet,
    TableData,
    TableRef,
)
from xlr8.services import crud
from xlr8.services import table as svc

router = APIRouter(prefix="/table", tags=["table"])

SessionDep = Annotated[Session, Depends(get_session)]


def _run(session: Session, table_id: uuid.UUID, op: Callable[[Table], pl.DataFrame]) -> TableData:
    """Look up the table, run op on it, and map service errors to HTTP errors."""
    table = crud.get_table(session, table_id)
    if table is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Table not found")
    try:
        df = op(table)
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    except FileNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Table file not found")
    types = svc.get_columns(table)
    columns = [
        Column(name=c, type=types[c], values=svc.get_enum(table, c) if types[c] == ColumnType.ENUM else None)
        for c in df.columns
    ]
    return TableData(columns=columns, rows=df.rows())


@router.post("/open", response_model=TableData)
def open_table(body: TableRef, session: SessionDep):
    """Return the table's contents."""
    return _run(session, body.table_id, svc.load_table)


@router.post("/columns/add", response_model=TableData)
def add_column(body: ColumnAdd, session: SessionDep):
    """Insert an empty column."""
    return _run(session, body.table_id, lambda t: svc.add_column(session, t, body.column, body.name, body.type))


@router.post("/columns/update", response_model=TableData)
def update_column(body: ColumnUpdate, session: SessionDep):
    """Rename a column and/or change its type."""
    return _run(session, body.table_id, lambda t: svc.update_column(session, t, body.name, body.new_name, body.type))


@router.post("/columns/delete", response_model=TableData)
def delete_column(body: ColumnDelete, session: SessionDep):
    """Delete a column."""
    return _run(session, body.table_id, lambda t: svc.delete_column(session, t, body.name))


@router.post("/enums/set", response_model=TableData)
def set_enum(body: EnumSet, session: SessionDep):
    """Replace a column's allowed enum values."""
    return _run(session, body.table_id, lambda t: svc.set_enum(session, t, body.name, body.values))


@router.post("/cells/set", response_model=TableData)
def set_cell(body: CellSet, session: SessionDep):
    """Set one cell's value."""
    return _run(session, body.table_id, lambda t: svc.set_cell(session, t, body.cell, body.value))
