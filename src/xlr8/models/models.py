import uuid
from importlib.metadata import version

from sqlalchemy.orm import Mapped, mapped_column

from xlr8.db import Base


class Table(Base):
    __tablename__ = "tables"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    version: Mapped[str] = mapped_column(default=version("xlr8"))
    name: Mapped[str]
    path: Mapped[str]
