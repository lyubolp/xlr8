"""Fixtures for functional tests."""

from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def create(client: TestClient) -> Callable[..., dict[str, Any]]:
    """Return a function that creates a table via the API and returns its JSON."""

    def create(path: str = "t") -> dict[str, Any]:
        response = client.post("/tables", json={"name": "T", "path": path})
        assert response.status_code == 201
        return response.json()

    return create
