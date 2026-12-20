"""Unit tests for services.crud."""

import uuid
from collections.abc import Callable
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from xlr8.models.models import Table
from xlr8.services import crud
from xlr8.services import table as svc


def test_create_table_creates_empty_file(session: Session, root: Path) -> None:
    """A missing CSV is created, along with its parent dirs."""
    table = crud.create_table(session, "t", "sub/dir/t")
    assert (root / "sub/dir/t.csv").read_text() == ""
    assert table.columns == {}
    assert svc.load_table(table).is_empty()


def test_create_table_keeps_existing_file_and_infers_types(root: Path, make_table: Callable[[str], Table]) -> None:
    """An existing CSV is left untouched and its column types are inferred."""
    csv = "s,i,f,b,d\nx,1,1.5,true,2024-01-01\n"
    table = make_table(csv)
    assert (root / "t.csv").read_text() == csv
    assert table.columns == {"s": "str", "i": "int", "f": "float", "b": "bool", "d": "str"}


def test_create_table_rejects_escape(session: Session) -> None:
    """A path outside root_dir raises ValueError and nothing is stored."""
    with pytest.raises(ValueError):
        crud.create_table(session, "t", "../t")
    assert crud.list_tables(session) == []


def test_get_list_update_delete(session: Session, root: Path, make_table: Callable[[str], Table]) -> None:
    """Basic table CRUD, including missing ids."""
    table = make_table("a\n1\n")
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
