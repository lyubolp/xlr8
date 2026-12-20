"""Functional tests for routes.tables (/tables)."""

import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient


def test_table_crud(client: TestClient, root: Path, create: Callable[..., dict[str, Any]]) -> None:
    """Create, read, list, rename and delete a table."""
    table = create("sub/t")
    assert table["name"] == "T"
    assert table["path"] == "sub/t"
    assert (root / "sub/t.csv").exists()

    assert client.get(f"/tables/{table['id']}").json() == table
    assert client.get("/tables").json() == [table]

    response = client.patch(f"/tables/{table['id']}", json={"name": "New"})
    assert response.status_code == 200
    assert response.json()["name"] == "New"

    assert client.delete(f"/tables/{table['id']}").status_code == 204
    assert client.get(f"/tables/{table['id']}").status_code == 404
    assert client.get("/tables").json() == []


def test_create_table_rejects_escape(client: TestClient) -> None:
    """A path outside root_dir is a 400."""
    assert client.post("/tables", json={"name": "T", "path": "../t"}).status_code == 400


@pytest.mark.parametrize(
    ("method", "body"),
    [("get", None), ("patch", {"name": "x"}), ("delete", None)],
)
def test_missing_table_is_404(client: TestClient, method: str, body: dict[str, str] | None) -> None:
    """Unknown ids are a 404."""
    response = client.request(method, f"/tables/{uuid.uuid4()}", json=body)
    assert response.status_code == 404


def test_invalid_id_is_422(client: TestClient) -> None:
    """Non-uuid ids fail validation."""
    assert client.get("/tables/not-a-uuid").status_code == 422
