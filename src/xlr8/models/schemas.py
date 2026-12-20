import uuid
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict


class ColumnType(StrEnum):
    STR = "str"
    INT = "int"
    FLOAT = "float"
    BOOL = "bool"


class TableCreate(BaseModel):
    name: str
    path: str


class TableUpdate(BaseModel):
    name: str


class TableRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    version: str
    name: str
    path: str


class TableRef(BaseModel):
    table_id: uuid.UUID


class ColumnAdd(TableRef):
    column: str
    name: str
    type: ColumnType


class ColumnUpdate(TableRef):
    name: str
    new_name: str | None = None
    type: ColumnType | None = None


class ColumnDelete(TableRef):
    name: str


class CellSet(TableRef):
    cell: str
    value: bool | str | int | float | None


class Column(BaseModel):
    name: str
    type: ColumnType


class TableData(BaseModel):
    columns: list[Column]
    rows: list[list[Any]]
