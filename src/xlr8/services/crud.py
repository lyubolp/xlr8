import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from xlr8.models.models import Table
from xlr8.services.table import infer_columns, resolve_path


def create_table(session: Session, name: str, path: str) -> Table:
    file = resolve_path(path)
    file.parent.mkdir(parents=True, exist_ok=True)
    file.touch()
    table = Table(name=name, path=path)
    table.columns = infer_columns(table)
    session.add(table)
    session.commit()
    return table


def get_table(session: Session, table_id: uuid.UUID) -> Table | None:
    return session.get(Table, table_id)


def list_tables(session: Session) -> list[Table]:
    return list(session.scalars(select(Table)))


def update_table_name(session: Session, table_id: uuid.UUID, name: str) -> Table | None:
    table = session.get(Table, table_id)
    if table is not None:
        table.name = name
        session.commit()
    return table


def delete_table(session: Session, table_id: uuid.UUID) -> bool:
    table = session.get(Table, table_id)
    if table is None:
        return False
    session.delete(table)
    session.commit()
    return True
