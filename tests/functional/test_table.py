"""Functional tests for routes.table (/table)."""

import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient


def test_edit_table_contents(client: TestClient, root: Path, create: Callable[..., dict[str, Any]]) -> None:
    """Build up a table through the API and check the returned data and the CSV."""
    table_id = create()["id"]

    response = client.post("/table/open", json={"table_id": table_id})
    assert response.status_code == 200
    assert response.json() == {"columns": [], "rows": []}

    client.post("/table/columns/add", json={"table_id": table_id, "column": "A", "name": "n", "type": "int"})
    client.post("/table/columns/add", json={"table_id": table_id, "column": "A", "name": "s", "type": "str"})
    client.post("/table/cells/set", json={"table_id": table_id, "cell": "A1", "value": "x"})
    response = client.post("/table/cells/set", json={"table_id": table_id, "cell": "B2", "value": "5"})
    assert response.json() == {
        "columns": [{"name": "s", "type": "str"}, {"name": "n", "type": "int"}],
        "rows": [["x", None], [None, 5]],
    }

    response = client.post(
        "/table/columns/update", json={"table_id": table_id, "name": "n", "new_name": "f", "type": "float"}
    )
    assert response.json()["columns"][1] == {"name": "f", "type": "float"}
    assert response.json()["rows"][1] == [None, 5.0]

    response = client.post("/table/columns/delete", json={"table_id": table_id, "name": "s"})
    assert response.json() == {"columns": [{"name": "f", "type": "float"}], "rows": [[None], [5.0]]}
    assert (root / "t.csv").read_text() == "f\n\n5.0\n"


@pytest.mark.parametrize(
    ("url", "body"),
    [
        ("/table/columns/add", {"column": "C", "name": "x", "type": "str"}),
        ("/table/columns/update", {"name": "a", "type": "bool"}),
        ("/table/columns/delete", {"name": "missing"}),
        ("/table/cells/set", {"cell": "A1", "value": 1.5}),
        ("/table/cells/set", {"cell": "nope", "value": 1}),
    ],
)
def test_invalid_operation_is_400(
    client: TestClient, root: Path, create: Callable[..., dict[str, Any]], url: str, body: dict[str, Any]
) -> None:
    """Service ValueErrors become 400s with the message as detail."""
    (root / "t.csv").write_text("a\n2\n")
    table_id = create()["id"]
    response = client.post(url, json={"table_id": table_id, **body})
    assert response.status_code == 400
    assert response.json()["detail"]


def test_unknown_table_is_404(client: TestClient) -> None:
    """Operating on an unknown table id is a 404."""
    assert client.post("/table/open", json={"table_id": str(uuid.uuid4())}).status_code == 404


def test_missing_file_is_404(client: TestClient, root: Path, create: Callable[..., dict[str, Any]]) -> None:
    """A table whose CSV was deleted is a 404."""
    table_id = create()["id"]
    (root / "t.csv").unlink()
    response = client.post("/table/open", json={"table_id": table_id})
    assert response.status_code == 404
    assert response.json()["detail"] == "Table file not found"


def test_invalid_column_type_is_422(client: TestClient, create: Callable[..., dict[str, Any]]) -> None:
    """Unknown column types fail validation."""
    table_id = create()["id"]
    body = {"table_id": table_id, "column": "A", "name": "x", "type": "date"}
    assert client.post("/table/columns/add", json=body).status_code == 422
