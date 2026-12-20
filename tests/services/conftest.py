"""Fixtures for service tests."""

from collections.abc import Callable
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from xlr8.models.models import Table
from xlr8.services import crud


@pytest.fixture
def make_table(session: Session, root: Path) -> Callable[[str], Table]:
    """Return a function that writes csv to root/t.csv and registers it as a table."""

    def make(csv: str) -> Table:
        (root / "t.csv").write_text(csv)
        return crud.create_table(session, "t", "t")

    return make
