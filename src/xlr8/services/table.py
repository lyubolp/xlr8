"""Operations on a table's CSV contents."""

import re
from collections.abc import Mapping
from pathlib import Path

import polars as pl
from sqlalchemy.orm import Session

from xlr8.config import settings
from xlr8.models.models import Enum, Table
from xlr8.models.schemas import ColumnType, DatePart
from xlr8.services.dates import normalize_parts, parse_date

DTYPES = {
    ColumnType.STR: pl.String,
    ColumnType.INT: pl.Int64,
    ColumnType.FLOAT: pl.Float64,
    ColumnType.BOOL: pl.Boolean,
    ColumnType.ENUM: pl.String,
    ColumnType.FORMULA: pl.String,
    ColumnType.DATE: pl.String,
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


def get_date_parts(table: Table) -> dict[str, list[DatePart]]:
    """Return the parts of each date column, as DatePart."""
    return {name: [DatePart(p) for p in parts] for name, parts in table.date_parts.items()}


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


def _save(
    session: Session,
    table: Table,
    df: pl.DataFrame,
    types: dict[str, ColumnType],
    date_parts: dict[str, list[DatePart]] | None = None,
) -> pl.DataFrame:
    """Write the CSV and store the column types and date parts (None keeps them), dropping those no longer used."""
    # ponytail: CSV is written before the commit; a failed commit leaves them out of sync
    df.write_csv(resolve_path(table.path))
    table.columns = {name: types[name] for name in df.columns}
    if date_parts is None:
        date_parts = get_date_parts(table)
    table.date_parts = {name: list(date_parts[name]) for name in df.columns if types[name] == ColumnType.DATE}
    session.commit()
    return df


def get_enum(table: Table, name: str) -> list[str]:
    """Return the allowed values of a column's enum, sorted."""
    # ponytail: sorted since rows have no order; add a position column to Enum if user-defined order matters
    return sorted(e.value for e in table.enums if e.column_name == name)


def get_enum_colors(table: Table, name: str) -> dict[str, str]:
    """Return the colors of a column's enum values; values without one are left out."""
    if name not in table.columns:
        raise ValueError(f"No such column: {name}")
    return {e.value: e.color for e in table.enums if e.column_name == name and e.color is not None}


def _cast(
    s: pl.Series,
    column_type: ColumnType,
    values: list[str] | None = None,
    date_parts: list[DatePart] | None = None,
) -> pl.Series:
    """Strict conversion that never silently loses data. Raises InvalidOperationError, or ValueError for dates.

    Enum columns are strings; values are the allowed ones. Date columns are strings holding date_parts.
    """
    if column_type == ColumnType.DATE:
        dates = [None if v is None else parse_date(v, date_parts or []) for v in s.cast(pl.String)]
        return pl.Series(s.name, dates, dtype=pl.String)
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


def _check_date_parts(column_type: ColumnType | None, date_parts: list[DatePart] | None) -> list[DatePart]:
    """Return the normalized parts, empty if it isn't a date column. Date columns need parts, others can't have any."""
    if column_type == ColumnType.DATE:
        return normalize_parts(date_parts or [])
    if date_parts is not None:
        raise ValueError("Only date columns can have date parts")
    return []


def _change_date_parts(s: pl.Series, old: list[DatePart], new: list[DatePart]) -> pl.Series:
    """Prepare a date column's values for new parts. Fails if that would lose, make up or reinterpret data."""
    if old == new or s.null_count() == len(s):
        return s
    full = {DatePart.YEAR, DatePart.MONTH, DatePart.DATE}
    if full <= set(old) & set(new) and DatePart.TIMESTAMP not in new:
        return s.str.head(len("YYYY-MM-DD"))  # only the weekday differs, and it follows from the date
    raise ValueError(f"Can't change the date parts of {s.name}: it has values")


def add_column(
    session: Session,
    table: Table,
    column: str,
    name: str,
    column_type: ColumnType,
    date_parts: list[DatePart] | None = None,
) -> pl.DataFrame:
    """Insert an empty column at the given letter, shifting later columns right."""
    parts = _check_date_parts(column_type, date_parts)
    index = parse_column(column)
    df = load_table(table)
    if index > df.width:
        raise ValueError(f"Column {column.upper()} is past the end of the table")
    if name in df.columns:
        raise ValueError(f"Column already exists: {name}")
    df.insert_column(index, pl.Series(name, [None] * df.height, dtype=DTYPES[column_type]))
    return _save(session, table, df, get_columns(table) | {name: column_type}, get_date_parts(table) | {name: parts})


def update_column(
    session: Session,
    table: Table,
    name: str,
    new_name: str | None = None,
    column_type: ColumnType | None = None,
    date_parts: list[DatePart] | None = None,
) -> pl.DataFrame:
    """Rename a column and/or change its type. Fails if existing values can't be converted.

    date_parts goes with column_type date; None keeps the parts of a column that already is one.
    """
    df = load_table(table)
    _require_column(df, name)
    types = get_columns(table)
    all_parts = get_date_parts(table)
    if column_type == ColumnType.DATE and date_parts is None:
        date_parts = all_parts.get(name)
    parts = _check_date_parts(column_type, date_parts)
    if column_type is not None:
        s = df[name]
        if types[name] == column_type == ColumnType.DATE:
            s = _change_date_parts(s, all_parts[name], parts)
        try:
            df = df.with_columns(_cast(s, column_type, get_enum(table, name), parts))
        except pl.exceptions.InvalidOperationError as e:
            raise ValueError(f"Can't convert {name} to {column_type}") from e
        types[name] = column_type
        all_parts[name] = parts
    if new_name is not None and new_name != name:
        if new_name in df.columns:
            raise ValueError(f"Column already exists: {new_name}")
        df = df.rename({name: new_name})
        for e in table.enums:
            if e.column_name == name:
                e.column_name = new_name
        types[new_name] = types.pop(name)
        all_parts[new_name] = all_parts.pop(name, [])
    return _save(session, table, df, types, all_parts)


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


def set_enum_colors(session: Session, table: Table, name: str, colors: Mapping[str, str | None]) -> pl.DataFrame:
    """Set the colors of enum values; None removes one. Values not in colors keep theirs.

    If any value is unknown, nothing is changed.
    """
    df = load_table(table)
    _require_column(df, name)
    enums = {e.value: e for e in table.enums if e.column_name == name}
    unknown = [v for v in colors if v not in enums]
    if unknown:
        raise ValueError(f"{name} has no enum values {unknown}")
    for value, color in colors.items():
        enums[value].color = color
    session.commit()
    return df


def get_cell(table: Table, cell: str) -> bool | str | int | float | None:
    """Return one cell's raw value, as stored in the CSV (formulas and dates as typed). Rows past the end are None."""
    col, row = parse_cell(cell)
    df = load_table(table)
    if col >= df.width:
        raise ValueError(f"No column {cell[0].upper()}")
    return df[row, col] if row < df.height else None


def set_cell(session: Session, table: Table, cell: str, value: bool | str | float | None) -> pl.DataFrame:
    """Set one cell; see set_cells."""
    return set_cells(session, table, {cell: value})


def set_cells(session: Session, table: Table, cells: Mapping[str, bool | str | float | None]) -> pl.DataFrame:
    """Set cells, converting values to their column's type. "" clears a cell. Rows past the end are added.

    If any cell or value is invalid, nothing is changed.
    """
    df = load_table(table)
    types = get_columns(table)
    date_parts = get_date_parts(table)
    converted = []
    for cell, value in cells.items():
        col, row = parse_cell(cell)
        if col >= df.width:
            raise ValueError(f"No column {cell[0].upper()}")
        name = df.columns[col]
        # Via str so 1.5 -> int fails instead of truncating
        s = pl.Series(values=[None if value in ("", None) else str(value)])
        try:
            converted.append((row, name, _cast(s, types[name], get_enum(table, name), date_parts.get(name))[0]))
        except pl.exceptions.InvalidOperationError as e:
            raise ValueError(f"{cell}: Can't convert {value!r} to {types[name]}") from e
        except ValueError as e:
            raise ValueError(f"{cell}: {e}") from e
    height = max((row + 1 for row, _, _ in converted), default=0)
    if height > df.height:
        df = pl.concat([df, df.clear(height - df.height)])
    for row, name, value in converted:
        df[row, name] = value
    return _save(session, table, df, types)


def delete_row(session: Session, table: Table, row: int) -> pl.DataFrame:
    """Delete a row (1 is the first data row) and update the references in formulas to the rows that move up."""
    df = load_table(table)
    if not 1 <= row <= df.height:
        raise ValueError(f"No row {row}")
    df = pl.concat([df.head(row - 1), df.tail(df.height - row)])
    types = get_columns(table)
    for name in df.columns:
        if types[name] == ColumnType.FORMULA:
            values = [_remove_row(v, row) if v is not None and v.startswith("=") else v for v in df[name]]
            df = df.with_columns(pl.Series(name, values, dtype=pl.String))
    return _save(session, table, df, types)


def _remove_row(formula: str, row: int) -> str:
    """Adjust a formula's references to a row's deletion. Ranges shrink; references to only that row become #REF!."""

    def adjust(match: re.Match[str]) -> str:
        col1, row1, colon, col2, row2 = match.groups()
        start = int(row1)
        end = int(row2) if row2 else start
        low, high = min(start, end), max(start, end)
        low, high = low - (low > row), high - (high >= row)
        if low > high:
            return "#REF!"  # not valid in a formula, so the cell shows an error
        start, end = (low, high) if start <= end else (high, low)
        return f"{col1}{start}{colon}{col2}{end}" if colon else f"{col1}{start}"

    cell = r"([A-Za-z])([1-9][0-9]*)"
    return re.sub(rf"\b{cell}(?:(\s*:\s*){cell})?\b", adjust, formula)
