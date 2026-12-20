"""CRUD on table records."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from xlr8.models.models import Table
from xlr8.services.table import infer_columns, resolve_path


def create_table(session: Session, name: str, path: str) -> Table:
    """Create a table, its CSV file and parent dirs if missing, and store the inferred column types."""
    file = resolve_path(path)
    file.parent.mkdir(parents=True, exist_ok=True)
    file.touch()
    table = Table(name=name, path=path)
    table.columns = dict(infer_columns(table))
    session.add(table)
    session.commit()
    return table


def get_table(session: Session, table_id: uuid.UUID) -> Table | None:
    """Get a table by id, or None."""
    return session.get(Table, table_id)


def list_tables(session: Session) -> list[Table]:
    """List all tables."""
    return list(session.scalars(select(Table)))


def update_table_name(session: Session, table_id: uuid.UUID, name: str) -> Table | None:
    """Rename a table; returns None if it doesn't exist."""
    table = session.get(Table, table_id)
    if table is not None:
        table.name = name
        session.commit()
    return table


def delete_table(session: Session, table_id: uuid.UUID) -> bool:
    """Delete a table record; returns False if it doesn't exist. The CSV file is kept."""
    table = session.get(Table, table_id)
    if table is None:
        return False
    session.delete(table)
    session.commit()
    return True
