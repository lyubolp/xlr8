"""Unit tests for services.table."""

from collections.abc import Callable
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from xlr8.models.models import Table
from xlr8.models.schemas import ColumnType, DatePart
from xlr8.services import crud
from xlr8.services import table as svc


def read_csv(root: Path) -> str:
    """Return the contents of root/t.csv."""
    return (root / "t.csv").read_text()


# Paths and parsing


def test_resolve_path_adds_csv(root: Path) -> None:
    """A missing .csv suffix is added, an existing one isn't doubled."""
    assert svc.resolve_path("a/b") == root.resolve() / "a/b.csv"
    assert svc.resolve_path("a/b.csv") == root.resolve() / "a/b.csv"


def test_resolve_path_rejects_escape() -> None:
    """Paths outside root_dir raise ValueError."""
    with pytest.raises(ValueError):
        svc.resolve_path("../outside")


def test_resolve_path_rejects_symlink_escape(root: Path, tmp_path_factory: pytest.TempPathFactory) -> None:
    """A symlink pointing outside root_dir is rejected."""
    (root / "link").symlink_to(tmp_path_factory.mktemp("outside"))
    with pytest.raises(ValueError):
        svc.resolve_path("link/t")


@pytest.mark.parametrize(("column", "index"), [("A", 0), ("c", 2), ("Z", 25)])
def test_parse_column(column: str, index: int) -> None:
    """Column letters map to 0-based indexes, case-insensitively."""
    assert svc.parse_column(column) == index


@pytest.mark.parametrize("column", ["", "AA", "1", "é"])
def test_parse_column_invalid(column: str) -> None:
    """Anything but a single letter raises ValueError."""
    with pytest.raises(ValueError):
        svc.parse_column(column)


@pytest.mark.parametrize(("cell", "expected"), [("A1", (0, 0)), ("c2", (2, 1)), ("B10", (1, 9))])
def test_parse_cell(cell: str, expected: tuple[int, int]) -> None:
    """Cells map to 0-based (column, row); row 1 is the first data row."""
    assert svc.parse_cell(cell) == expected


@pytest.mark.parametrize("cell", ["A", "1", "A0", "AA1", "A-1", "A01"])
def test_parse_cell_invalid(cell: str) -> None:
    """Malformed cells raise ValueError."""
    with pytest.raises(ValueError):
        svc.parse_cell(cell)


# Columns


def test_load_table_uses_stored_types(make_table: Callable[[str], Table]) -> None:
    """Stored column types override Polars' inference."""
    table = make_table("a\n1\n")
    table.columns = {"a": "str"}
    assert svc.load_table(table)["a"].to_list() == ["1"]


def test_add_column_inserts_and_shifts(session: Session, root: Path, make_table: Callable[[str], Table]) -> None:
    """A new empty column is inserted at the letter, shifting later ones right."""
    table = make_table("a,b\n1,2\n")
    df = svc.add_column(session, table, "B", "new", ColumnType.FLOAT)
    assert df.columns == ["a", "new", "b"]
    assert df["new"].to_list() == [None]
    assert table.columns == {"a": "int", "new": "float", "b": "int"}
    assert read_csv(root) == "a,new,b\n1,,2\n"


def test_add_column_at_end_and_to_empty_table(session: Session) -> None:
    """Columns can be appended, including to an empty table."""
    table = crud.create_table(session, "t", "t")
    svc.add_column(session, table, "A", "a", ColumnType.STR)
    df = svc.add_column(session, table, "B", "b", ColumnType.INT)
    assert df.columns == ["a", "b"]
    assert table.columns == {"a": "str", "b": "int"}


@pytest.mark.parametrize(("column", "name"), [("C", "new"), ("A", "a"), ("1", "new")])
def test_add_column_invalid(
    session: Session, root: Path, column: str, name: str, make_table: Callable[[str], Table]
) -> None:
    """Past the end, duplicate names and bad letters raise ValueError."""
    table = make_table("a\n1\n")
    with pytest.raises(ValueError):
        svc.add_column(session, table, column, name, ColumnType.STR)
    assert read_csv(root) == "a\n1\n"


def test_update_column_renames(session: Session, make_table: Callable[[str], Table]) -> None:
    """Renaming keeps position and type."""
    table = make_table("a,b\n1,x\n")
    df = svc.update_column(session, table, "a", new_name="z")
    assert df.columns == ["z", "b"]
    assert table.columns == {"z": "int", "b": "str"}


def test_update_column_rename_and_cast(session: Session, make_table: Callable[[str], Table]) -> None:
    """Rename and type change can happen together."""
    table = make_table("a\n1\n0\n")
    df = svc.update_column(session, table, "a", new_name="flag", column_type=ColumnType.BOOL)
    assert df["flag"].to_list() == [True, False]
    assert table.columns == {"flag": "bool"}


@pytest.mark.parametrize(
    ("csv", "column_type", "expected"),
    [
        ("a\n1\n2\n", ColumnType.STR, ["1", "2"]),
        ("a\n1.0\n2.0\n", ColumnType.INT, [1, 2]),
        ("a\n1\n2\n", ColumnType.FLOAT, [1.0, 2.0]),
        ("a\nTRUE\nfalse\n", ColumnType.BOOL, [True, False]),
    ],
)
def test_update_column_casts(
    session: Session,
    csv: str,
    column_type: ColumnType,
    expected: list[object],
    make_table: Callable[[str], Table],
) -> None:
    """Lossless type changes convert the values."""
    table = make_table(csv)
    assert svc.update_column(session, table, "a", column_type=column_type)["a"].to_list() == expected
    assert table.columns == {"a": column_type}


@pytest.mark.parametrize(
    ("csv", "column_type"),
    [
        ("a\n1.5\n", ColumnType.INT),
        ("a\nx\n", ColumnType.INT),
        ("a\n2\n", ColumnType.BOOL),
        ("a\nyes\n", ColumnType.BOOL),
    ],
)
def test_update_column_lossy_cast_fails(
    session: Session, root: Path, csv: str, column_type: ColumnType, make_table: Callable[[str], Table]
) -> None:
    """Casts that would lose data raise ValueError and leave the table unchanged."""
    table = make_table(csv)
    before = dict(table.columns)
    with pytest.raises(ValueError):
        svc.update_column(session, table, "a", column_type=column_type)
    assert table.columns == before
    assert read_csv(root) == csv


@pytest.mark.parametrize(("name", "new_name"), [("missing", "x"), ("a", "b")])
def test_update_column_invalid(session: Session, name: str, new_name: str, make_table: Callable[[str], Table]) -> None:
    """Unknown columns and renames onto existing names raise ValueError."""
    table = make_table("a,b\n1,2\n")
    with pytest.raises(ValueError):
        svc.update_column(session, table, name, new_name=new_name)


def test_delete_column(session: Session, root: Path, make_table: Callable[[str], Table]) -> None:
    """Deleting removes the column from the CSV and the stored types."""
    table = make_table("a,b\n1,2\n")
    assert svc.delete_column(session, table, "a").columns == ["b"]
    assert table.columns == {"b": "int"}
    assert read_csv(root) == "b\n2\n"
    with pytest.raises(ValueError):
        svc.delete_column(session, table, "a")


# Enums


def test_set_enum_replaces_values(session: Session, make_table: Callable[[str], Table]) -> None:
    """Values are deduplicated, replaced per column, and other columns' enums are untouched."""
    table = make_table("a,b\nx,y\n")
    svc.set_enum(session, table, "b", ["q"])
    svc.set_enum(session, table, "a", ["x", "y", "x"])
    svc.set_enum(session, table, "a", ["y", "z"])
    assert svc.get_enum(table, "a") == ["y", "z"]
    assert svc.get_enum(table, "b") == ["q"]


def test_set_enum_invalid(session: Session, make_table: Callable[[str], Table]) -> None:
    """Unknown columns and dropping a value an enum column still holds raise ValueError."""
    table = make_table("a\nx\n")
    with pytest.raises(ValueError):
        svc.set_enum(session, table, "missing", ["x"])
    svc.set_enum(session, table, "a", ["x"])
    svc.update_column(session, table, "a", column_type=ColumnType.ENUM)
    with pytest.raises(ValueError):
        svc.set_enum(session, table, "a", ["y"])
    assert svc.get_enum(table, "a") == ["x"]


def test_enum_colors(session: Session, make_table: Callable[[str], Table]) -> None:
    """Colors survive changes to the enum and renames, and an unknown value changes nothing."""
    table = make_table("a\nx\n")
    svc.set_enum(session, table, "a", ["x", "y"])
    svc.set_enum_colors(session, table, "a", {"x": "#111111", "y": "#222222"})
    with pytest.raises(ValueError):
        svc.set_enum_colors(session, table, "a", {"x": "#333333", "missing": "#333333"})
    svc.set_enum(session, table, "a", ["x", "z"])
    svc.update_column(session, table, "a", new_name="b")
    assert svc.get_enum_colors(table, "b") == {"x": "#111111"}
    svc.set_enum_colors(session, table, "b", {"x": None})
    assert svc.get_enum_colors(table, "b") == {}
    with pytest.raises(ValueError):
        svc.get_enum_colors(table, "a")


def test_enum_column(session: Session, root: Path, make_table: Callable[[str], Table]) -> None:
    """An enum column only takes its values, is stored as plain strings, and its enum follows renames and deletes."""
    table = make_table("a,c\nx,1\n")
    with pytest.raises(ValueError):
        svc.update_column(session, table, "a", column_type=ColumnType.ENUM)  # no values yet
    svc.set_enum(session, table, "a", ["x", "y"])
    svc.update_column(session, table, "a", new_name="b", column_type=ColumnType.ENUM)
    assert table.columns == {"b": "enum", "c": "int"}
    assert svc.get_enum(table, "b") == ["x", "y"]

    assert svc.set_cell(session, table, "A2", "y")["b"].to_list() == ["x", "y"]
    assert read_csv(root) == "b,c\nx,1\ny,\n"
    with pytest.raises(ValueError):
        svc.set_cell(session, table, "A1", "z")

    svc.delete_column(session, table, "b")
    assert table.enums == []


# Cells


@pytest.mark.parametrize(
    ("cell", "value", "expected"),
    [
        ("A1", "7", 7),
        ("A1", 7, 7),
        ("B1", 3, 3.0),
        ("C1", "False", False),
        ("C1", True, True),
        ("D1", 5, "5"),
        ("A1", "", None),
        ("D1", None, None),
    ],
)
def test_set_cell_converts(
    session: Session,
    cell: str,
    value: bool | str | float | None,
    expected: object,
    make_table: Callable[[str], Table],
) -> None:
    """Values are converted to the column's type; "" and None clear the cell."""
    table = make_table("i,f,b,s\n1,1.5,true,x\n")
    df = svc.set_cell(session, table, cell, value)
    assert df[0, svc.parse_cell(cell)[0]] == expected


def test_set_cell_pads_rows(session: Session, root: Path, make_table: Callable[[str], Table]) -> None:
    """Writing past the last row appends null rows."""
    table = make_table("a,b\n1,x\n")
    df = svc.set_cell(session, table, "A3", 9)
    assert df.rows() == [(1, "x"), (None, None), (9, None)]
    assert read_csv(root) == "a,b\n1,x\n,\n9,\n"


@pytest.mark.parametrize(("cell", "value"), [("A1", 1.5), ("A1", "x"), ("B1", 2), ("C1", 1), ("Z1", 1)])
def test_set_cell_invalid(
    session: Session, root: Path, cell: str, value: bool | str | float | None, make_table: Callable[[str], Table]
) -> None:
    """Unconvertible values and missing columns raise ValueError and leave the CSV unchanged."""
    csv = "i,b\n1,true\n"
    table = make_table(csv)
    with pytest.raises(ValueError):
        svc.set_cell(session, table, cell, value)
    assert read_csv(root) == csv


def test_get_cell(make_table: Callable[[str], Table]) -> None:
    """Raw values are returned; rows past the end are empty, columns past the end are an error."""
    table = make_table("a,b\n1,=A1\n")
    assert svc.get_cell(table, "A1") == 1
    assert svc.get_cell(table, "B1") == "=A1"
    assert svc.get_cell(table, "A2") is None
    with pytest.raises(ValueError, match="No column C"):
        svc.get_cell(table, "C1")


def test_date_column(session: Session, root: Path, make_table: Callable[[str], Table]) -> None:
    """Date values are validated and stored with leading zeros; the parts follow the column."""
    table = make_table("d\n2026-1\n")
    parts = [DatePart.MONTH, DatePart.YEAR]
    svc.update_column(session, table, "d", column_type=ColumnType.DATE, date_parts=parts)
    svc.set_cell(session, table, "A2", "2026-12")
    assert (root / "t.csv").read_text() == "d\n2026-01\n2026-12\n"
    with pytest.raises(ValueError, match="expected YYYY-MM"):
        svc.set_cell(session, table, "A1", "December")

    svc.update_column(session, table, "d", new_name="e")
    svc.update_column(session, table, "e", column_type=ColumnType.DATE)
    assert svc.get_date_parts(table) == {"e": ["year", "month"]}
    svc.add_column(session, table, "A", "m", ColumnType.DATE, [DatePart.MONTH])
    svc.set_cell(session, table, "A1", 5)
    assert svc.load_table(table).rows() == [("05", "2026-01"), (None, "2026-12")]

    svc.update_column(session, table, "e", column_type=ColumnType.STR)
    assert svc.get_date_parts(table) == {"m": ["month"]}
    svc.delete_column(session, table, "m")
    assert svc.get_date_parts(table) == {}


def test_change_date_parts(session: Session, make_table: Callable[[str], Table]) -> None:
    """With values only the weekday of a full date can be added or removed; without, anything goes."""
    table = make_table("d\n2026-12-25\n")
    full = [DatePart.YEAR, DatePart.MONTH, DatePart.DATE]

    def update(parts: list[DatePart]) -> str | None:
        return svc.update_column(session, table, "d", column_type=ColumnType.DATE, date_parts=parts)["d"][0]

    assert update(full) == "2026-12-25"
    assert update([*full, DatePart.DAY]) == "2026-12-25 Friday"
    assert update(full) == "2026-12-25"
    for parts in [[DatePart.YEAR], [DatePart.YEAR, DatePart.MONTH], [DatePart.TIMESTAMP]]:
        with pytest.raises(ValueError, match="it has values"):
            update(parts)
    svc.set_cell(session, table, "A1", None)
    assert update([DatePart.TIMESTAMP]) is None
    assert svc.get_date_parts(table) == {"d": ["timestamp"]}


def test_date_parts_invalid(session: Session, make_table: Callable[[str], Table]) -> None:
    """Date columns need parts, other columns can't have any."""
    table = make_table("d\n2026\n")
    with pytest.raises(ValueError, match="at least one"):
        svc.update_column(session, table, "d", column_type=ColumnType.DATE)
    with pytest.raises(ValueError, match="at least one"):
        svc.add_column(session, table, "B", "e", ColumnType.DATE)
    with pytest.raises(ValueError, match="Only date columns"):
        svc.update_column(session, table, "d", date_parts=[DatePart.YEAR])


def test_set_cells(session: Session, root: Path, make_table: Callable[[str], Table]) -> None:
    """Several cells are set at once, padding rows up to the last one."""
    table = make_table("a,b\n1,x\n")
    df = svc.set_cells(session, table, {"B3": "z", "a1": "5", "B1": None})
    assert df.rows() == [(5, None), (None, None), (None, "z")]
    assert read_csv(root) == "a,b\n5,\n,\n,z\n"


@pytest.mark.parametrize("cell", ["A2", "Z1", "A0"])
def test_set_cells_is_all_or_nothing(
    session: Session, root: Path, cell: str, make_table: Callable[[str], Table]
) -> None:
    """One invalid cell rejects the whole change, and the error names it."""
    table = make_table("a,b\n1,x\n")
    with pytest.raises(ValueError, match=f"{cell}|No column {cell[0]}"):
        svc.set_cells(session, table, {"B1": "y", cell: "text"})
    assert read_csv(root) == "a,b\n1,x\n"


def test_delete_row(session: Session, root: Path, make_table: Callable[[str], Table]) -> None:
    """Later rows move up; the last remaining row can be deleted, keeping columns and types."""
    table = make_table("a,b\n1,x\n2,y\n")
    assert svc.delete_row(session, table, 1).rows() == [(2, "y")]
    assert read_csv(root) == "a,b\n2,y\n"
    assert svc.delete_row(session, table, 1).rows() == []
    assert svc.set_cell(session, table, "A1", 3).rows() == [(3, None)]


@pytest.mark.parametrize("row", [-1, 0, 2])
def test_delete_row_invalid(session: Session, root: Path, row: int, make_table: Callable[[str], Table]) -> None:
    """Rows that don't exist raise ValueError and leave the CSV unchanged."""
    table = make_table("a\n1\n")
    with pytest.raises(ValueError, match=f"No row {row}"):
        svc.delete_row(session, table, row)
    assert read_csv(root) == "a\n1\n"


@pytest.mark.parametrize(
    ("formula", "expected"),
    [
        ("=A1+b3*A10", "=A1+b2*A9"),
        ("=A2+1", "=#REF!+1"),
        ("=SUM(A1:A3)", "=SUM(A1:A2)"),
        ("=SUM(A2:B4)", "=SUM(A2:B3)"),
        ("=SUM(A1:A2)", "=SUM(A1:A1)"),
        ("=SUM(A3 : A1)", "=SUM(A2 : A1)"),
        ("=SUM(A2:B2)", "=SUM(#REF!)"),
        ("=1e5+2.5", "=1e5+2.5"),
        ("A3", "A3"),
    ],
)
def test_delete_row_updates_formulas(
    session: Session, formula: str, expected: str, make_table: Callable[[str], Table]
) -> None:
    """Deleting row 2 adjusts references in formula columns only."""
    table = make_table("f,s\nx,=A3\n,\n")
    svc.update_column(session, table, "f", column_type=ColumnType.FORMULA)
    svc.set_cell(session, table, "A1", formula)
    assert svc.delete_row(session, table, 2).rows() == [(expected, "=A3")]
