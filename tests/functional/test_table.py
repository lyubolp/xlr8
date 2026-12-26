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
        "columns": [
            {"name": "s", "type": "str", "values": None, "colors": None, "date_parts": None},
            {"name": "n", "type": "int", "values": None, "colors": None, "date_parts": None},
        ],
        "rows": [["x", None], [None, 5]],
    }

    response = client.post(
        "/table/columns/update", json={"table_id": table_id, "name": "n", "new_name": "f", "type": "float"}
    )
    assert response.json()["columns"][1] == {
        "name": "f",
        "type": "float",
        "values": None,
        "colors": None,
        "date_parts": None,
    }
    assert response.json()["rows"][1] == [None, 5.0]

    response = client.post("/table/columns/delete", json={"table_id": table_id, "name": "s"})
    assert response.json() == {
        "columns": [{"name": "f", "type": "float", "values": None, "colors": None, "date_parts": None}],
        "rows": [[None], [5.0]],
    }
    assert (root / "t.csv").read_text() == "f\n\n5.0\n"


def test_enum_column(client: TestClient, root: Path, create: Callable[..., dict[str, Any]]) -> None:
    """Define an enum, make a column use it, and only its values are accepted."""
    (root / "t.csv").write_text("size\nS\n")
    table_id = create()["id"]

    client.post("/table/enums/set", json={"table_id": table_id, "name": "size", "values": ["S", "M"]})
    response = client.post("/table/columns/update", json={"table_id": table_id, "name": "size", "type": "enum"})
    assert response.json()["columns"] == [
        {"name": "size", "type": "enum", "values": ["M", "S"], "colors": {}, "date_parts": None}
    ]

    response = client.post("/table/cells/set", json={"table_id": table_id, "cell": "A2", "value": "M"})
    assert response.json()["rows"] == [["S"], ["M"]]
    response = client.post("/table/cells/set", json={"table_id": table_id, "cell": "A1", "value": "XL"})
    assert response.status_code == 400
    assert (root / "t.csv").read_text() == "size\nS\nM\n"


def test_enum_colors(client: TestClient, root: Path, create: Callable[..., dict[str, Any]]) -> None:
    """Set, read, change and delete the colors of enum values; only #rrggbb is accepted."""
    (root / "t.csv").write_text("size\nS\n")
    ref = {"table_id": create()["id"], "name": "size"}
    client.post("/table/enums/set", json={**ref, "values": ["S", "M"]})
    client.post("/table/columns/update", json={**ref, "type": "enum"})

    response = client.post("/table/enums/colors/set", json={**ref, "colors": {"S": "#AABBCC", "M": "#112233"}})
    assert response.json()["columns"][0]["colors"] == {"S": "#aabbcc", "M": "#112233"}
    client.post("/table/enums/colors/set", json={**ref, "colors": {"S": "#000000"}})
    assert client.post("/table/enums/colors", json=ref).json() == {"S": "#000000", "M": "#112233"}
    response = client.post("/table/enums/colors/delete", json={**ref, "values": ["S"]})
    assert response.json()["columns"][0]["colors"] == {"M": "#112233"}

    for color in ("red", "#fff", "#11223g", "#112233;", None):
        response = client.post("/table/enums/colors/set", json={**ref, "colors": {"M": color}})
        assert response.status_code == 422


def test_formula_column(client: TestClient, root: Path, create: Callable[..., dict[str, Any]]) -> None:
    """The CSV keeps the raw formula, the response has the evaluated value; other columns are untouched."""
    (root / "t.csv").write_text("n\n1\n")
    table_id = create()["id"]

    client.post("/table/columns/add", json={"table_id": table_id, "column": "B", "name": "f", "type": "formula"})
    response = client.post("/table/cells/set", json={"table_id": table_id, "cell": "B1", "value": "=A1+1"})
    assert response.json()["rows"] == [[1, 2]]
    assert (root / "t.csv").read_text() == "n,f\n1,=A1+1\n"

    response = client.post("/table/cells/raw", json={"table_id": table_id, "cell": "B1"})
    assert response.json() == {"value": "=A1+1"}
    response = client.post("/table/cells/raw", json={"table_id": table_id, "cell": "A1"})
    assert response.json() == {"value": 1}

    response = client.post("/table/cells/set", json={"table_id": table_id, "cell": "B2", "value": "=1/0"})
    assert response.status_code == 200
    assert response.json()["rows"] == [[1, 2], [None, "#ERROR: Division by zero"]]


def test_date_column(client: TestClient, root: Path, create: Callable[..., dict[str, Any]]) -> None:
    """The CSV and the raw endpoint have the stored value, the response has the formatted one."""
    table_id = create()["id"]
    body = {"table_id": table_id, "column": "A", "name": "d", "type": "date", "date_parts": ["month", "year"]}
    response = client.post("/table/columns/add", json=body)
    assert response.json()["columns"] == [
        {"name": "d", "type": "date", "values": None, "colors": None, "date_parts": ["year", "month"]}
    ]

    response = client.post("/table/cells/set", json={"table_id": table_id, "cell": "A2", "value": "2026-12"})
    assert response.json()["rows"] == [[None], ["December 2026"]]
    response = client.post("/table/cells/raw", json={"table_id": table_id, "cell": "A2"})
    assert response.json() == {"value": "2026-12"}
    assert (root / "t.csv").read_text() == "d\n\n2026-12\n"

    body = {"table_id": table_id, "name": "d", "type": "date", "date_parts": ["month"]}
    assert client.post("/table/columns/update", json=body).status_code == 400


@pytest.mark.parametrize(
    ("url", "body"),
    [
        ("/table/columns/add", {"column": "C", "name": "x", "type": "str"}),
        ("/table/columns/update", {"name": "a", "type": "bool"}),
        ("/table/columns/delete", {"name": "missing"}),
        ("/table/cells/set", {"cell": "A1", "value": 1.5}),
        ("/table/cells/set", {"cell": "nope", "value": 1}),
        ("/table/cells/raw", {"cell": "B1"}),
        ("/table/cells/raw", {"cell": "nope"}),
        ("/table/enums/set", {"name": "missing", "values": ["x"]}),
        ("/table/enums/colors", {"name": "missing"}),
        ("/table/enums/colors/set", {"name": "a", "colors": {"missing": "#112233"}}),
        ("/table/enums/colors/delete", {"name": "a", "values": ["missing"]}),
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
    body = {"table_id": table_id, "column": "A", "name": "x", "type": "nope"}
    assert client.post("/table/columns/add", json=body).status_code == 422


def test_set_many_cells_and_delete_row(client: TestClient, root: Path, create: Callable[..., dict[str, Any]]) -> None:
    """Fill rows in one request, then delete one; formulas keep pointing at their own row."""
    (root / "t.csv").write_text("n,total\n1,\n")
    ref = {"table_id": create()["id"]}
    client.post("/table/columns/update", json={**ref, "name": "total", "type": "formula"})
    cells = {"B1": "=A1*2", "A2": 5, "B2": "=A2*2", "A3": 7, "B3": "=A1+A3"}
    response = client.post("/table/cells/set-many", json={**ref, "cells": cells})
    assert response.json()["rows"] == [[1, 2], [5, 10], [7, 8]]

    response = client.post("/table/rows/delete", json={**ref, "row": 1})
    assert response.json()["rows"] == [[5, 10], [7, "#ERROR: Invalid formula"]]

    response = client.post("/table/cells/set-many", json={**ref, "cells": {"A1": 6, "A2": "x"}})
    assert (response.status_code, response.json()["detail"]) == (400, "A2: Can't convert 'x' to int")
    assert client.post("/table/open", json=ref).json()["rows"][0] == [5, 10]
    assert client.post("/table/rows/delete", json={**ref, "row": 9}).status_code == 400
