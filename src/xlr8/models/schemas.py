"""Pydantic request/response schemas."""

import uuid
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict


class ColumnType(StrEnum):
    """Supported column types."""

    STR = "str"
    INT = "int"
    FLOAT = "float"
    BOOL = "bool"
    ENUM = "enum"


class TableCreate(BaseModel):
    """Request body for creating a table."""

    name: str
    path: str


class TableUpdate(BaseModel):
    """Request body for updating a table; only the name is updatable."""

    name: str


class TableRead(BaseModel):
    """Table metadata returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    version: str
    name: str
    path: str


class TableRef(BaseModel):
    """Request body referencing a table by id."""

    table_id: uuid.UUID


class ColumnAdd(TableRef):
    """Insert an empty column at a column letter."""

    column: str
    name: str
    type: ColumnType


class ColumnUpdate(TableRef):
    """Rename and/or change the type of a column."""

    name: str
    new_name: str | None = None
    type: ColumnType | None = None


class ColumnDelete(TableRef):
    """Delete a column by name."""

    name: str


class EnumSet(TableRef):
    """Replace a column's allowed enum values."""

    name: str
    values: list[str]


class CellSet(TableRef):
    """Set one cell's value; null clears it."""

    cell: str
    value: bool | str | int | float | None


class Column(BaseModel):
    """A column's name and type."""

    name: str
    type: ColumnType
    values: list[str] | None = None  # allowed values, enum columns only


class TableData(BaseModel):
    """A table's columns and rows."""

    columns: list[Column]
    rows: list[list[Any]]
