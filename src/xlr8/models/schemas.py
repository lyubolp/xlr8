import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict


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


class TableData(BaseModel):
    columns: list[str]
    rows: list[list[Any]]
