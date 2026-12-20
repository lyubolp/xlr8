"""Shared fixtures: a temp root_dir, an in-memory database and a test client."""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import StaticPool, create_engine
from sqlalchemy.orm import Session, sessionmaker

# Settings are read at import time; root_dir is overridden per test by the `root` fixture
os.environ.setdefault("ROOT_DIR", ".")

from xlr8.app import app
from xlr8.config import settings
from xlr8.db import Base, get_session


@pytest.fixture(autouse=True)
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point root_dir at a fresh temp dir."""
    monkeypatch.setattr(settings, "root_dir", tmp_path)
    return tmp_path


@pytest.fixture
def session() -> Iterator[Session]:
    """Yield a session on a fresh in-memory database."""
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    with sessionmaker(engine)() as session:
        yield session


@pytest.fixture
def client(session: Session) -> Iterator[TestClient]:
    """Yield a test client whose routes use the `session` fixture's database."""
    app.dependency_overrides[get_session] = lambda: session
    yield TestClient(app)
    app.dependency_overrides.clear()
