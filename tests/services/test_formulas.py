"""Unit tests for services.formulas."""

import ast

import polars as pl
import pytest

from xlr8.services import formulas
from xlr8.services.formulas import FormulaError, Value


def evaluate(formula: str) -> Value:
    """Evaluate a formula in D1 of a table with ints in A, floats and an empty cell in B, and text in C."""
    df = pl.DataFrame({"a": [1, 2, 3], "b": [0.5, None, 1.5], "c": ["x", "y", "z"], "f": [formula, "=A1+1", None]})
    return formulas.evaluate(df, "f", 0)


@pytest.mark.parametrize(
    ("op", "expected"), [(ast.Add, 8), (ast.Sub, 4), (ast.Mult, 12), (ast.Div, 3)], ids=lambda v: str(v)
)
def test_arithmetic(op: type[ast.operator], expected: int) -> None:
    """Each operator is applied to its operands in order."""
    assert formulas.arithmetic(op, 6, 2) == expected


def test_arithmetic_errors() -> None:
    """Text, division by zero, overflow and other operators are errors; empty counts as 0."""
    assert formulas.arithmetic(ast.Add, None, 2) == 2
    for op, left, right in [(ast.Add, "x", 1), (ast.Div, 1, None), (ast.Mult, 2**62, 2), (ast.Pow, 2, 2)]:
        with pytest.raises(FormulaError):
            formulas.arithmetic(op, left, right)


def test_sum_values() -> None:
    """Empty values count as 0, text is an error."""
    assert formulas.sum_values([]) == 0
    assert formulas.sum_values([1, None, 2.5]) == 3.5
    with pytest.raises(FormulaError, match="Not a number: x"):
        formulas.sum_values([1, "x"])


@pytest.mark.parametrize(
    ("formula", "expected"),
    [
        ("=8*5 + 2", 42),
        ("= 2*(3+4)", 14),
        ("=-A2+5", 3),
        ("=-2*-3", 6),
        ("=A1+A2", 3),
        ("=a1/A2", 0.5),
        ("=A1+B2", 1),
        ("=A1+A99", 1),
        ("=C1", "x"),
        ("=D2*10", 20),
        ("=SUM(A2:B2)", 2),
        ("=SUM(A1:A3)", 6),
        ("=sum(B3 : A1)", 8),
        ("=SUM(A1:A999999999)", 6),
        ("=SUM(A50:A60)", 0),
        ("=SUM(A1:A3, B1, 10)*2", 33),
        ("=SUM(D2:D3)", 2),
        ("plain", "plain"),
    ],
)
def test_evaluate(formula: str, expected: Value) -> None:
    """Arithmetic, references and SUM can be combined; text without a leading = is returned as is."""
    assert evaluate(formula) == expected


@pytest.mark.parametrize(
    ("formula", "message"),
    [
        ("=", "Invalid formula"),
        ("=1+", "Invalid formula"),
        ("=A1:A2", "Invalid formula"),
        ("='x'", "Invalid formula"),
        ("=True", "Invalid formula"),
        ("=A1.real", "Invalid formula"),
        ("=9**9**9", "Unsupported operator"),
        ("=1/0", "Division by zero"),
        ("=1e999", "Number out of range"),
        ("=" + "9" * 400, "Number out of range"),
        ("=A1+C1", "Not a number: x"),
        ("=SUM(A1:C1)", "Not a number: x"),
        ("=Z1", "No column Z"),
        ("=SUM(A50:Z60)", "No column E"),
        ("=A0+1", "Invalid cell: A0"),
        ("=foo", "Invalid cell: foo"),
        ("=open(A1)", "Unknown function: open"),
        ("=D1", "Circular reference"),
        ("=SUM(D1:D3)", "Circular reference"),
        ("=" + "-" * 100_000 + "1", "Too many nested formulas"),
    ],
    ids=lambda v: v[:20],
)
def test_evaluate_error(formula: str, message: str) -> None:
    """Anything that can't be evaluated is returned as error text instead of raising."""
    assert evaluate(formula) == f"#ERROR: {message}"


def test_evaluate_chains() -> None:
    """Long running totals work with a shared cache, and repeated references aren't evaluated repeatedly."""
    df = pl.DataFrame({"n": [1] * 3000, "f": ["=A1"] + [f"=B{i}+A{i + 1}" for i in range(1, 3000)]})
    cache = {}
    assert [formulas.evaluate(df, "f", i, cache) for i in range(3000)] == list(range(1, 3001))
    assert formulas.evaluate(df, "f", 2999) == "#ERROR: Too many nested formulas"

    df = pl.DataFrame({"f": ["=1"] + [f"=A{i}+A{i}" for i in range(1, 60)]})
    assert formulas.evaluate(df, "f", 59) == 2**59


def test_evaluate_cycle() -> None:
    """Every cell of a cycle is an error."""
    df = pl.DataFrame({"f": ["=A2", "=A1", "=1"]})
    cache = {}
    results = [formulas.evaluate(df, "f", i, cache) for i in range(3)]
    assert results == ["#ERROR: Circular reference", "#ERROR: Circular reference", 1]
