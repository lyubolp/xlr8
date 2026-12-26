"""Pydantic request/response schemas."""

import uuid
from enum import StrEnum
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, StringConstraints

HexColor = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$", to_lower=True)]


class ColumnType(StrEnum):
    """Supported column types."""

    STR = "str"
    INT = "int"
    FLOAT = "float"
    BOOL = "bool"
    ENUM = "enum"
    FORMULA = "formula"
    DATE = "date"


class DatePart(StrEnum):
    """What a date column's cells hold; any combination, except that timestamp stands alone."""

    YEAR = "year"
    MONTH = "month"
    DATE = "date"  # day of the month
    DAY = "day"  # Monday-Sunday
    TIMESTAMP = "timestamp"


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
    date_parts: list[DatePart] | None = None  # date columns only, required for them


class ColumnUpdate(TableRef):
    """Rename and/or change the type of a column."""

    name: str
    new_name: str | None = None
    type: ColumnType | None = None
    date_parts: list[DatePart] | None = None  # only with type date; None keeps a date column's parts


class ColumnDelete(TableRef):
    """Delete a column by name."""

    name: str


class EnumSet(TableRef):
    """Replace a column's allowed enum values."""

    name: str
    values: list[str]


class EnumRef(TableRef):
    """Request body referencing a column's enum by column name."""

    name: str


class EnumColorsSet(EnumRef):
    """Set the colors of some enum values, e.g. {"done": "#1fb26b"}; the others keep theirs."""

    colors: dict[str, HexColor]


class EnumColorsDelete(EnumRef):
    """Remove the colors of some enum values; the values themselves stay."""

    values: list[str]


class CellRef(TableRef):
    """Request body referencing a cell, e.g. "C2"."""

    cell: str


class CellSet(CellRef):
    """Set one cell's value; null clears it."""

    value: bool | str | int | float | None


class CellsSet(TableRef):
    """Set several cells at once, e.g. {"A1": 5, "B1": null}; null clears a cell."""

    cells: dict[str, bool | str | int | float | None]


class RowDelete(TableRef):
    """Delete a row by number; row 1 is the first data row."""

    row: int


class CellValue(BaseModel):
    """One cell's value."""

    value: bool | str | int | float | None


class Column(BaseModel):
    """A column's name and type."""

    name: str
    type: ColumnType
    values: list[str] | None = None  # allowed values, enum columns only
    colors: dict[str, str] | None = None  # value -> "#rrggbb" for values that have one, enum columns only
    date_parts: list[DatePart] | None = None  # date columns only

    @classmethod
    def create(
        cls,
        name: str,
        column_type: ColumnType,
        enum_values: list[str],
        enum_colors: dict[str, str],
        date_parts: list[DatePart] | None,
    ) -> Column:
        """Build a column, keeping the enum values and colors only if it's an enum column."""
        is_enum = column_type == ColumnType.ENUM
        return cls(
            name=name,
            type=column_type,
            values=enum_values if is_enum else None,
            colors=enum_colors if is_enum else None,
            date_parts=date_parts,
        )


class TableData(BaseModel):
    """A table's columns and rows."""

    columns: list[Column]
    rows: list[list[Any]]
