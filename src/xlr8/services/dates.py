"""Parsing and formatting of date cells.

A date column has a set of parts (e.g. month + year) and its cells hold only those. Stored values look like
"2026-12-25 Friday", without the parts that weren't picked, or "2026-12-25T14:30:00" for timestamps.
"""

import re
from calendar import day_name, month_name
from collections.abc import Iterable
from datetime import date, datetime

from xlr8.models.schemas import DatePart

NUMERIC = {DatePart.YEAR: "YYYY", DatePart.MONTH: "MM", DatePart.DATE: "DD"}  # in stored order


def normalize_parts(parts: Iterable[DatePart]) -> list[DatePart]:
    """Deduplicate and order the parts; raise ValueError if they can't be combined."""
    result = [p for p in DatePart if p in set(parts)]
    if not result:
        raise ValueError("A date column needs at least one date part")
    if DatePart.TIMESTAMP in result and len(result) > 1:
        raise ValueError("timestamp already includes the other date parts, so it can't be combined with them")
    return result


def parse_date(value: str, parts: list[DatePart]) -> str:
    """Validate a value and return it in its stored form. The weekday of a full date is optional and filled in."""
    value = value.strip()
    result = _parse_timestamp(value) if DatePart.TIMESTAMP in parts else _parse_parts(value, parts)
    if result is None:
        raise ValueError(f"Invalid date {value!r}, expected {_describe(parts)}")
    return result


def format_date(value: str, parts: list[DatePart]) -> str:
    """Turn a stored value into the one to show, e.g. "2026-12" -> "December 2026"."""
    try:
        value = parse_date(value, parts)
    except ValueError:
        return value  # the CSV was edited by hand; show the value so it can be fixed
    if DatePart.TIMESTAMP in parts:
        return value.replace("T", " ")
    *_, weekday = value.split(" ") if DatePart.DAY in parts else [""]
    numbers = dict(zip([p for p in NUMERIC if p in parts], value.split(" ")[0].split("-")))
    words = []
    if DatePart.DATE in numbers:
        words.append(str(int(numbers[DatePart.DATE])))
    if DatePart.MONTH in numbers:
        words.append(month_name[int(numbers[DatePart.MONTH])])
    if DatePart.YEAR in numbers:
        words.append(numbers[DatePart.YEAR])
    return ", ".join(filter(None, [weekday, " ".join(words)]))


def _describe(parts: list[DatePart]) -> str:
    if DatePart.TIMESTAMP in parts:
        return "YYYY-MM-DD HH:MM:SS"
    numbers = "-".join(form for p, form in NUMERIC.items() if p in parts)
    return " ".join(filter(None, [numbers, "Monday-Sunday" if DatePart.DAY in parts else ""]))


def _parse_timestamp(value: str) -> str | None:
    # fromisoformat also accepts a date without a time, which would make up a midnight
    if re.match(r"[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}", value) is None:
        return None
    try:
        return datetime.fromisoformat(value).isoformat()
    except ValueError:
        return None


def _parse_parts(value: str, parts: list[DatePart]) -> str | None:
    numeric = [p for p in NUMERIC if p in parts]
    pattern = "-".join("([0-9]{4})" if p == DatePart.YEAR else "([0-9]{1,2})" for p in numeric)
    if DatePart.DAY in parts:
        pattern += r"(?:\s+([A-Za-z]+))?" if numeric else "([A-Za-z]+)"
    match = re.fullmatch(pattern, value)
    if match is None:
        return None

    numbers = {p: int(n) for p, n in zip(numeric, match.groups())}
    try:
        # The defaults allow every value of the missing parts: 2000 is a leap year, January has 31 days
        day = date(numbers.get(DatePart.YEAR, 2000), numbers.get(DatePart.MONTH, 1), numbers.get(DatePart.DATE, 1))
    except ValueError:
        return None
    result = "-".join(f"{n:04}" if p == DatePart.YEAR else f"{n:02}" for p, n in numbers.items())
    if DatePart.DAY not in parts:
        return result

    weekday = (match.groups()[-1] or "").capitalize()
    if len(numeric) == len(NUMERIC):  # a full date has only one possible weekday
        weekday = weekday or day_name[day.weekday()]
        if weekday != day_name[day.weekday()]:
            return None
    if weekday not in list(day_name):
        return None
    return f"{result} {weekday}".strip()
