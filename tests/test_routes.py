"""Integration tests hitting the HTTP routes."""

import uuid
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient


def create(client: TestClient, path: str = "t") -> dict[str, Any]:
    """Create a table via the API and return its JSON."""
    response = client.post("/tables", json={"name": "T", "path": path})
    assert response.status_code == 201
    return response.json()


# /tables


def test_table_crud(client: TestClient, root: Path) -> None:
    """Create, read, list, rename and delete a table."""
    table = create(client, "sub/t")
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


# /table


def test_edit_table_contents(client: TestClient, root: Path) -> None:
    """Build up a table through the API and check the returned data and the CSV."""
    table_id = create(client)["id"]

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
def test_invalid_operation_is_400(client: TestClient, root: Path, url: str, body: dict[str, Any]) -> None:
    """Service ValueErrors become 400s with the message as detail."""
    (root / "t.csv").write_text("a\n2\n")
    table_id = create(client)["id"]
    response = client.post(url, json={"table_id": table_id, **body})
    assert response.status_code == 400
    assert response.json()["detail"]


def test_unknown_table_is_404(client: TestClient) -> None:
    """Operating on an unknown table id is a 404."""
    assert client.post("/table/open", json={"table_id": str(uuid.uuid4())}).status_code == 404


def test_missing_file_is_404(client: TestClient, root: Path) -> None:
    """A table whose CSV was deleted is a 404."""
    table_id = create(client)["id"]
    (root / "t.csv").unlink()
    response = client.post("/table/open", json={"table_id": table_id})
    assert response.status_code == 404
    assert response.json()["detail"] == "Table file not found"


def test_invalid_column_type_is_422(client: TestClient) -> None:
    """Unknown column types fail validation."""
    table_id = create(client)["id"]
    body = {"table_id": table_id, "column": "A", "name": "x", "type": "date"}
    assert client.post("/table/columns/add", json=body).status_code == 422
