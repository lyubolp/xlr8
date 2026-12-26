"""Routes operating on a single table's contents."""

from collections.abc import Iterator
from typing import Annotated, Any

import polars as pl
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from xlr8.db import get_session
from xlr8.models.models import Table
from xlr8.models.schemas import (
    CellRef,
    CellSet,
    CellsSet,
    CellValue,
    Column,
    ColumnAdd,
    ColumnDelete,
    ColumnType,
    ColumnUpdate,
    EnumColorsDelete,
    EnumColorsSet,
    EnumRef,
    EnumSet,
    RowDelete,
    TableData,
    TableRef,
)
from xlr8.services import crud, dates, formulas
from xlr8.services import table as table_service

router = APIRouter(prefix="/table", tags=["table"])

SessionDep = Annotated[Session, Depends(get_session)]


def _get_table(body: TableRef, session: SessionDep) -> Iterator[Table]:
    """Yield the table referenced in the body, and map errors raised by the route to HTTP errors.

    The parameter must be named `body`, like in the routes: FastAPI then parses both from the same JSON object
    instead of expecting one key per parameter.
    """
    table = crud.get_table(session, body.table_id)
    if table is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Table not found")
    try:
        yield table
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    except FileNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Table file not found")


TableDep = Annotated[Table, Depends(_get_table)]


def _build_table_response(table: Table, df: pl.DataFrame) -> TableData:
    """Build the response from a table and its raw contents, evaluating formulas and formatting dates."""
    types = table_service.get_columns(table)
    date_parts = table_service.get_date_parts(table)
    columns = [
        Column.create(
            c, types[c], table_service.get_enum(table, c), table_service.get_enum_colors(table, c), date_parts.get(c)
        )
        for c in df.columns
    ]
    cache: formulas.Cache = {}

    def display(name: str, row: int, value: Any) -> Any:
        if types[name] == ColumnType.FORMULA:
            return formulas.evaluate(df, name, row, cache)
        if types[name] == ColumnType.DATE and value is not None:
            return dates.format_date(value, date_parts[name])
        return value

    rows = [[display(c, i, v) for c, v in zip(df.columns, row)] for i, row in enumerate(df.rows())]
    return TableData(columns=columns, rows=rows)


@router.post("/open", response_model=TableData)
def open_table(table: TableDep):
    """Return the table's contents."""
    df = table_service.load_table(table)
    return _build_table_response(table, df)


@router.get("/columns")
def get_column_types():
    """Return the column types."""
    return [item.value for item in ColumnType]


@router.post("/columns/add", response_model=TableData)
def add_column(body: ColumnAdd, table: TableDep, session: SessionDep):
    """Insert an empty column."""
    df = table_service.add_column(session, table, body.column, body.name, body.type, body.date_parts)
    return _build_table_response(table, df)


@router.post("/columns/update", response_model=TableData)
def update_column(body: ColumnUpdate, table: TableDep, session: SessionDep):
    """Rename a column and/or change its type."""
    df = table_service.update_column(session, table, body.name, body.new_name, body.type, body.date_parts)
    return _build_table_response(table, df)


@router.post("/columns/delete", response_model=TableData)
def delete_column(body: ColumnDelete, table: TableDep, session: SessionDep):
    """Delete a column."""
    df = table_service.delete_column(session, table, body.name)
    return _build_table_response(table, df)


@router.post("/rows/delete", response_model=TableData)
def delete_row(body: RowDelete, table: TableDep, session: SessionDep):
    """Delete a row, moving later ones up and updating formulas to match."""
    df = table_service.delete_row(session, table, body.row)
    return _build_table_response(table, df)


@router.post("/enums/set", response_model=TableData)
def set_enum(body: EnumSet, table: TableDep, session: SessionDep):
    """Replace a column's allowed enum values."""
    df = table_service.set_enum(session, table, body.name, body.values)
    return _build_table_response(table, df)


@router.post("/enums/colors", response_model=dict[str, str])
def get_enum_colors(body: EnumRef, table: TableDep):
    """Return the colors of a column's enum values, without the values that have none."""
    return table_service.get_enum_colors(table, body.name)


@router.post("/enums/colors/set", response_model=TableData)
def set_enum_colors(body: EnumColorsSet, table: TableDep, session: SessionDep):
    """Set (add or change) the colors of enum values; the others keep theirs."""
    df = table_service.set_enum_colors(session, table, body.name, body.colors)
    return _build_table_response(table, df)


@router.post("/enums/colors/delete", response_model=TableData)
def delete_enum_colors(body: EnumColorsDelete, table: TableDep, session: SessionDep):
    """Remove the colors of enum values."""
    df = table_service.set_enum_colors(session, table, body.name, dict.fromkeys(body.values))
    return _build_table_response(table, df)


@router.post("/cells/raw", response_model=CellValue)
def get_raw_cell(body: CellRef, table: TableDep):
    """Return one cell's raw value; differs from the table's contents only for formulas and dates."""
    return CellValue(value=table_service.get_cell(table, body.cell))


@router.post("/cells/set", response_model=TableData)
def set_cell(body: CellSet, table: TableDep, session: SessionDep):
    """Set one cell's value."""
    df = table_service.set_cell(session, table, body.cell, body.value)
    return _build_table_response(table, df)


@router.post("/cells/set-many", response_model=TableData)
def set_cells(body: CellsSet, table: TableDep, session: SessionDep):
    """Set several cells; if any value is invalid, none are changed."""
    df = table_service.set_cells(session, table, body.cells)
    return _build_table_response(table, df)
