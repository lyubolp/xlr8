"""SQLAlchemy ORM models."""

import uuid
from importlib.metadata import version

from sqlalchemy import JSON
from sqlalchemy.orm import Mapped, mapped_column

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
