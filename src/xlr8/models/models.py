"""SQLAlchemy ORM models."""

import uuid
from importlib.metadata import version

from sqlalchemy import JSON, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from xlr8.db import Base


class Table(Base):
    """A table: a CSV file under root_dir plus its column types."""

    __tablename__ = "tables"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    version: Mapped[str] = mapped_column(default=version("xlr8"))
    name: Mapped[str]
    path: Mapped[str]
    # Column name -> ColumnType value, in CSV column order. Reassign (don't mutate) to persist changes.
    columns: Mapped[dict[str, str]] = mapped_column(JSON, default=dict, server_default="{}")
    # Date column name -> its DatePart values. Reassign (don't mutate) to persist changes.
    date_parts: Mapped[dict[str, list[str]]] = mapped_column(JSON, default=dict, server_default="{}")
    enums: Mapped[list[Enum]] = relationship(back_populates="table", cascade="all, delete-orphan")


class Enum(Base):
    """Enum definitions."""

    __tablename__ = "enums"
    __table_args__ = (UniqueConstraint("table_id", "column_name", "value"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    table_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tables.id", ondelete="CASCADE"))
    table: Mapped[Table] = relationship(back_populates="enums")
    column_name: Mapped[str]
    value: Mapped[str]
    color: Mapped[str | None]  # "#rrggbb"; None if none was picked
