"""Evaluation of formula cells.

Formulas are parsed with Python's `ast` and only the node types handled in `_evaluate_node` are allowed; nothing is
ever passed to `eval`. Each operation is its own function that takes plain values, so it can be tested on its own.
"""

import ast
import math
import operator
import re
from collections.abc import Callable, Iterator

import polars as pl

from xlr8.services.table import parse_cell

type Value = bool | str | int | float | None


class FormulaError(ValueError):
    """A formula can't be evaluated; the message is shown in the cell."""


type Cache = dict[tuple[int, int], Value | FormulaError]  # by 0-based (column, row)

OPERATORS: dict[type[ast.operator], Callable[[float, float], float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}


def evaluate(df: pl.DataFrame, name: str, row: int, cache: Cache | None = None) -> Value:
    """Evaluate the cell in the given column and 0-based row of the table's raw contents.

    Errors are returned as "#ERROR: ..." text, so that one bad formula doesn't make the whole table unreadable. Share
    one cache between calls on the same df to avoid evaluating cells more than once.
    """
    try:
        return _evaluate_cell(df, df.get_column_index(name), row, {} if cache is None else cache)
    except FormulaError as e:
        return f"#ERROR: {e}"


def arithmetic(op: type[ast.operator], left: Value, right: Value) -> float:
    """Apply one of OPERATORS to two values."""
    if op not in OPERATORS:
        raise FormulaError("Unsupported operator")
    try:
        return _check_range(OPERATORS[op](_to_number(left), _to_number(right)))
    except ZeroDivisionError as e:
        raise FormulaError("Division by zero") from e


def sum_values(values: list[Value]) -> float:
    """Sum the values; empty cells count as 0."""
    return _check_range(sum(_to_number(v) for v in values))


FUNCTIONS: dict[str, Callable[[list[Value]], Value]] = {"SUM": sum_values}


def _to_number(value: Value) -> float:
    if value is None:
        return 0
    if isinstance(value, str):
        raise FormulaError(f"Not a number: {value}")
    return value


def _check_range(value: float) -> float:
    """Keep results within what a column can hold; also stops chained multiplications from growing without bound."""
    if (isinstance(value, int) and abs(value) >= 2**63) or not math.isfinite(value):
        raise FormulaError("Number out of range")
    return value


def _evaluate_cell(df: pl.DataFrame, col: int, row: int, cache: Cache) -> Value:
    """Return a cell's value, evaluating it if it holds a formula. Rows past the end are empty."""
    if col >= df.width:
        raise FormulaError(f"No column {chr(ord('A') + col)}")
    value = df[row, col] if row < df.height else None
    if not isinstance(value, str) or not value.startswith("="):
        return value
    if (col, row) not in cache:
        cache[col, row] = FormulaError("Circular reference")  # seen only if evaluating the cell leads back to it
        try:
            cache[col, row] = _evaluate_formula(df, value[1:], cache)
        except FormulaError as e:
            cache[col, row] = e
        except RecursionError, MemoryError:
            # ponytail: recursive, so ~200 formulas chained upwards fail (downwards is fine, the shared cache has the
            # rows above); evaluate in dependency order if that matters
            cache[col, row] = FormulaError("Too many nested formulas")
    result = cache[col, row]
    if isinstance(result, FormulaError):
        raise FormulaError(str(result))
    return result


def _evaluate_formula(df: pl.DataFrame, expression: str, cache: Cache) -> Value:
    # Ranges aren't valid Python, so turn them into strings: SUM(B2:C2) -> SUM("B2:C2")
    source = re.sub(r"\b([A-Za-z]\d+)\s*:\s*([A-Za-z]\d+)\b", r'"\1:\2"', expression.strip())
    try:
        node = ast.parse(source, mode="eval").body
    except (SyntaxError, ValueError) as e:
        raise FormulaError("Invalid formula") from e
    return _evaluate_node(df, node, cache)


def _evaluate_node(df: pl.DataFrame, node: ast.expr, cache: Cache) -> Value:
    match node:
        case ast.Constant(value=int() | float() as value) if not isinstance(value, bool):
            return _check_range(value)
        case ast.Name(id=cell):
            return _evaluate_cell(df, *_parse_reference(cell), cache)
        case ast.BinOp(left=left, op=op, right=right):
            return arithmetic(type(op), _evaluate_node(df, left, cache), _evaluate_node(df, right, cache))
        case ast.UnaryOp(op=ast.USub() | ast.UAdd() as op, operand=operand):
            sign = ast.Sub if isinstance(op, ast.USub) else ast.Add
            return arithmetic(sign, 0, _evaluate_node(df, operand, cache))
        case ast.Call(func=ast.Name(id=name), args=args, keywords=[]):
            if name.upper() not in FUNCTIONS:
                raise FormulaError(f"Unknown function: {name}")
            return FUNCTIONS[name.upper()]([v for arg in args for v in _evaluate_argument(df, arg, cache)])
    raise FormulaError("Invalid formula")


def _evaluate_argument(df: pl.DataFrame, node: ast.expr, cache: Cache) -> Iterator[Value]:
    """Yield the values of a function argument: every cell of a range, or a single expression's value."""
    if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
        yield _evaluate_node(df, node, cache)
        return
    start, _, end = node.value.partition(":")
    (col1, row1), (col2, row2) = _parse_reference(start), _parse_reference(end)
    for col in range(min(col1, col2), max(col1, col2) + 1):
        # Rows past the end are empty; max() keeps one so that a missing column is still an error
        for row in range(min(row1, row2), min(max(row1, row2) + 1, max(df.height, min(row1, row2) + 1))):
            yield _evaluate_cell(df, col, row, cache)


def _parse_reference(cell: str) -> tuple[int, int]:
    try:
        return parse_cell(cell)
    except ValueError as e:
        raise FormulaError(str(e)) from e
