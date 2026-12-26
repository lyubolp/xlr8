"""Operations on a table's CSV contents."""

import re
from pathlib import Path

import polars as pl
from sqlalchemy.orm import Session

from xlr8.config import settings
from xlr8.models.models import Enum, Table
from xlr8.models.schemas import ColumnType

DTYPES = {
    ColumnType.STR: pl.String,
    ColumnType.INT: pl.Int64,
    ColumnType.FLOAT: pl.Float64,
    ColumnType.BOOL: pl.Boolean,
    ColumnType.ENUM: pl.String,
    ColumnType.FORMULA: pl.String,
}
BOOLS = {"true": True, "false": False, "1": True, "0": False}


def resolve_path(table_path: str) -> Path:
    """Resolve a table path (adding .csv if missing) under root_dir; raise ValueError if it escapes."""
    if not table_path.endswith(".csv"):
        table_path += ".csv"
    root = settings.root_dir.resolve()
    path = (root / table_path).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"Table path escapes root_dir: {table_path}")
    return path


def parse_column(column: str) -> int:
    """Excel-style column letter A-Z -> 0-based index."""
    if re.fullmatch(r"[A-Z]", column.upper()) is None:
        raise ValueError(f"Invalid column: {column}")
    return ord(column.upper()) - ord("A")


def parse_cell(cell: str) -> tuple[int, int]:
    """Excel-style cell "C2" -> 0-based (column, row) = (2, 1). Row 1 is the first data row."""
    match = re.fullmatch(r"([A-Za-z])([1-9][0-9]*)", cell)
    if match is None:
        raise ValueError(f"Invalid cell: {cell}")
    return parse_column(match[1]), int(match[2]) - 1


def get_columns(table: Table) -> dict[str, ColumnType]:
    """Column types stored on the table, as ColumnType."""
    return {name: ColumnType(t) for name, t in table.columns.items()}


def load_table(table: Table) -> pl.DataFrame:
    """Read the CSV with the stored column types; an empty file gives an empty DataFrame."""
    path = resolve_path(table.path)
    if path.stat().st_size == 0:
        return pl.DataFrame()
    types = {name: DTYPES[t] for name, t in get_columns(table).items()}
    return pl.read_csv(path, schema_overrides=types)


def infer_columns(table: Table) -> dict[str, ColumnType]:
    """Column types Polars infers from the CSV; anything else (e.g. dates) becomes str."""
    schema = load_table(Table(path=table.path, columns={})).schema
    return {name: next((t for t, d in DTYPES.items() if dtype == d), ColumnType.STR) for name, dtype in schema.items()}


def _save(session: Session, table: Table, df: pl.DataFrame, types: dict[str, ColumnType]) -> pl.DataFrame:
    # ponytail: CSV is written before the commit; a failed commit leaves them out of sync
    df.write_csv(resolve_path(table.path))
    table.columns = {name: types[name] for name in df.columns}
    session.commit()
    return df


def get_enum(table: Table, name: str) -> list[str]:
    """Return the allowed values of a column's enum, sorted."""
    # ponytail: sorted since rows have no order; add a position column to Enum if user-defined order matters
    return sorted(e.value for e in table.enums if e.column_name == name)


def _cast(s: pl.Series, column_type: ColumnType, values: list[str] | None = None) -> pl.Series:
    """Strict conversion that never silently loses data. Raises InvalidOperationError.

    Enum columns are strings; values are the allowed ones.
    """
    if column_type == ColumnType.ENUM:
        s = s.cast(pl.String)
        if not s.drop_nulls().is_in(pl.Series(values or [], dtype=pl.String).implode()).all():
            raise pl.exceptions.InvalidOperationError("value not in enum")
        return s
    if column_type == ColumnType.BOOL:
        # Only true/false/1/0 (any case); Polars' own cast would turn 2 into true
        return s.cast(pl.String).str.to_lowercase().replace_strict(BOOLS, return_dtype=pl.Boolean)
    if column_type == ColumnType.INT and s.dtype.is_float() and (s % 1 != 0).any():
        raise pl.exceptions.InvalidOperationError("fractional values")
    return s.cast(DTYPES[column_type])


def _require_column(df: pl.DataFrame, name: str) -> None:
    if name not in df.columns:
        raise ValueError(f"No such column: {name}")


def add_column(session: Session, table: Table, column: str, name: str, column_type: ColumnType) -> pl.DataFrame:
    """Insert an empty column at the given letter, shifting later columns right."""
    index = parse_column(column)
    df = load_table(table)
    if index > df.width:
        raise ValueError(f"Column {column.upper()} is past the end of the table")
    if name in df.columns:
        raise ValueError(f"Column already exists: {name}")
    df.insert_column(index, pl.Series(name, [None] * df.height, dtype=DTYPES[column_type]))
    return _save(session, table, df, get_columns(table) | {name: column_type})


def update_column(
    session: Session,
    table: Table,
    name: str,
    new_name: str | None = None,
    column_type: ColumnType | None = None,
) -> pl.DataFrame:
    """Rename a column and/or change its type. Fails if existing values can't be converted."""
    df = load_table(table)
    _require_column(df, name)
    types = get_columns(table)
    if column_type is not None:
        try:
            df = df.with_columns(_cast(df[name], column_type, get_enum(table, name)))
        except pl.exceptions.InvalidOperationError as e:
            raise ValueError(f"Can't convert {name} to {column_type}") from e
        types[name] = column_type
    if new_name is not None and new_name != name:
        if new_name in df.columns:
            raise ValueError(f"Column already exists: {new_name}")
        df = df.rename({name: new_name})
        for e in table.enums:
            if e.column_name == name:
                e.column_name = new_name
        types[new_name] = types.pop(name)
    return _save(session, table, df, types)


def delete_column(session: Session, table: Table, name: str) -> pl.DataFrame:
    """Delete a column."""
    df = load_table(table)
    _require_column(df, name)
    table.enums = [e for e in table.enums if e.column_name != name]
    return _save(session, table, df.drop(name), get_columns(table))


def set_enum(session: Session, table: Table, name: str, values: list[str]) -> pl.DataFrame:
    """Replace a column's allowed enum values. Fails if an enum column holds a value that's no longer allowed."""
    df = load_table(table)
    _require_column(df, name)
    values = list(dict.fromkeys(values))
    if get_columns(table)[name] == ColumnType.ENUM:
        try:
            _cast(df[name], ColumnType.ENUM, values)
        except pl.exceptions.InvalidOperationError as e:
            raise ValueError(f"{name} holds values not in {values}") from e
    # Keep rows for values that stay: the unit of work inserts before deleting, which would hit the unique constraint
    kept = {e.value: e for e in table.enums if e.column_name == name}
    others = [e for e in table.enums if e.column_name != name]
    table.enums = others + [kept.get(v) or Enum(column_name=name, value=v) for v in values]
    session.commit()
    return df


def get_cell(table: Table, cell: str) -> bool | str | int | float | None:
    """Return one cell's raw value, as stored in the CSV (formulas aren't evaluated). Rows past the end are None."""
    col, row = parse_cell(cell)
    df = load_table(table)
    if col >= df.width:
        raise ValueError(f"No column {cell[0].upper()}")
    return df[row, col] if row < df.height else None


def set_cell(session: Session, table: Table, cell: str, value: bool | str | float | None) -> pl.DataFrame:
    """Set one cell, converting value to the column's type. "" clears it. Rows past the end are added."""
    col, row = parse_cell(cell)
    df = load_table(table)
    if col >= df.width:
        raise ValueError(f"No column {cell[0].upper()}")
    name = df.columns[col]
    try:
        # Via str so 1.5 -> int fails instead of truncating
        s = pl.Series(values=[None if value in ("", None) else str(value)])
        value = _cast(s, get_columns(table)[name], get_enum(table, name))[0]
    except pl.exceptions.InvalidOperationError as e:
        raise ValueError(f"Can't convert {value!r} to {get_columns(table)[name]}") from e
    if row >= df.height:
        df = pl.concat([df, df.clear(row + 1 - df.height)])
    df[row, name] = value
    return _save(session, table, df, get_columns(table))
