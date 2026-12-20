"""Unit tests for the service layer."""

import uuid
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from xlr8.models.models import Table
from xlr8.models.schemas import ColumnType
from xlr8.services import crud
from xlr8.services import table as svc


def make_table(session: Session, root: Path, csv: str) -> Table:
    """Write csv to root/t.csv and register it as a table."""
    (root / "t.csv").write_text(csv)
    return crud.create_table(session, "t", "t")


def read_csv(root: Path) -> str:
    """Contents of root/t.csv."""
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


# Table CRUD


def test_create_table_creates_empty_file(session: Session, root: Path) -> None:
    """A missing CSV is created, along with its parent dirs."""
    table = crud.create_table(session, "t", "sub/dir/t")
    assert (root / "sub/dir/t.csv").read_text() == ""
    assert table.columns == {}
    assert svc.load_table(table).is_empty()


def test_create_table_keeps_existing_file_and_infers_types(session: Session, root: Path) -> None:
    """An existing CSV is left untouched and its column types are inferred."""
    csv = "s,i,f,b,d\nx,1,1.5,true,2024-01-01\n"
    table = make_table(session, root, csv)
    assert read_csv(root) == csv
    assert table.columns == {"s": "str", "i": "int", "f": "float", "b": "bool", "d": "str"}


def test_create_table_rejects_escape(session: Session) -> None:
    """A path outside root_dir raises ValueError and nothing is stored."""
    with pytest.raises(ValueError):
        crud.create_table(session, "t", "../t")
    assert crud.list_tables(session) == []


def test_get_list_update_delete(session: Session, root: Path) -> None:
    """Basic table CRUD, including missing ids."""
    table = make_table(session, root, "a\n1\n")
    assert crud.get_table(session, table.id) is table
    assert crud.list_tables(session) == [table]

    renamed = crud.update_table_name(session, table.id, "new")
    assert renamed is not None
    assert renamed.name == "new"

    assert crud.delete_table(session, table.id)
    assert crud.get_table(session, table.id) is None
    assert (root / "t.csv").exists()

    missing = uuid.uuid4()
    assert crud.get_table(session, missing) is None
    assert crud.update_table_name(session, missing, "x") is None
    assert not crud.delete_table(session, missing)


# Columns


def test_load_table_uses_stored_types(session: Session, root: Path) -> None:
    """Stored column types override Polars' inference."""
    table = make_table(session, root, "a\n1\n")
    table.columns = {"a": "str"}
    assert svc.load_table(table)["a"].to_list() == ["1"]


def test_add_column_inserts_and_shifts(session: Session, root: Path) -> None:
    """A new empty column is inserted at the letter, shifting later ones right."""
    table = make_table(session, root, "a,b\n1,2\n")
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
def test_add_column_invalid(session: Session, root: Path, column: str, name: str) -> None:
    """Past the end, duplicate names and bad letters raise ValueError."""
    table = make_table(session, root, "a\n1\n")
    with pytest.raises(ValueError):
        svc.add_column(session, table, column, name, ColumnType.STR)
    assert read_csv(root) == "a\n1\n"


def test_update_column_renames(session: Session, root: Path) -> None:
    """Renaming keeps position and type."""
    table = make_table(session, root, "a,b\n1,x\n")
    df = svc.update_column(session, table, "a", new_name="z")
    assert df.columns == ["z", "b"]
    assert table.columns == {"z": "int", "b": "str"}


def test_update_column_rename_and_cast(session: Session, root: Path) -> None:
    """Rename and type change can happen together."""
    table = make_table(session, root, "a\n1\n0\n")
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
    session: Session, root: Path, csv: str, column_type: ColumnType, expected: list[object]
) -> None:
    """Lossless type changes convert the values."""
    table = make_table(session, root, csv)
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
def test_update_column_lossy_cast_fails(session: Session, root: Path, csv: str, column_type: ColumnType) -> None:
    """Casts that would lose data raise ValueError and leave the table unchanged."""
    table = make_table(session, root, csv)
    before = dict(table.columns)
    with pytest.raises(ValueError):
        svc.update_column(session, table, "a", column_type=column_type)
    assert table.columns == before
    assert read_csv(root) == csv


@pytest.mark.parametrize(("name", "new_name"), [("missing", "x"), ("a", "b")])
def test_update_column_invalid(session: Session, root: Path, name: str, new_name: str) -> None:
    """Unknown columns and renames onto existing names raise ValueError."""
    table = make_table(session, root, "a,b\n1,2\n")
    with pytest.raises(ValueError):
        svc.update_column(session, table, name, new_name=new_name)


def test_delete_column(session: Session, root: Path) -> None:
    """Deleting removes the column from the CSV and the stored types."""
    table = make_table(session, root, "a,b\n1,2\n")
    assert svc.delete_column(session, table, "a").columns == ["b"]
    assert table.columns == {"b": "int"}
    assert read_csv(root) == "b\n2\n"
    with pytest.raises(ValueError):
        svc.delete_column(session, table, "a")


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
    session: Session, root: Path, cell: str, value: bool | str | float | None, expected: object
) -> None:
    """Values are converted to the column's type; "" and None clear the cell."""
    table = make_table(session, root, "i,f,b,s\n1,1.5,true,x\n")
    df = svc.set_cell(session, table, cell, value)
    assert df[0, svc.parse_cell(cell)[0]] == expected


def test_set_cell_pads_rows(session: Session, root: Path) -> None:
    """Writing past the last row appends null rows."""
    table = make_table(session, root, "a,b\n1,x\n")
    df = svc.set_cell(session, table, "A3", 9)
    assert df.rows() == [(1, "x"), (None, None), (9, None)]
    assert read_csv(root) == "a,b\n1,x\n,\n9,\n"


@pytest.mark.parametrize(("cell", "value"), [("A1", 1.5), ("A1", "x"), ("B1", 2), ("C1", 1), ("Z1", 1)])
def test_set_cell_invalid(session: Session, root: Path, cell: str, value: bool | str | float | None) -> None:
    """Unconvertible values and missing columns raise ValueError and leave the CSV unchanged."""
    csv = "i,b\n1,true\n"
    table = make_table(session, root, csv)
    with pytest.raises(ValueError):
        svc.set_cell(session, table, cell, value)
    assert read_csv(root) == csv
