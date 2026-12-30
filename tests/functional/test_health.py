"""Functional tests for routes.health (/health)."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from xlr8.db import Base


def test_health_ok(client: TestClient) -> None:
    """A reachable, migrated database is healthy."""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_without_schema(client: TestClient, session: Session) -> None:
    """A database without the tables (e.g. migrations not applied) is a 503."""
    Base.metadata.drop_all(session.get_bind())
    assert client.get("/health").status_code == 503
