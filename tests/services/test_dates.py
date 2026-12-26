"""Unit tests for services.dates."""

import pytest

from xlr8.models.schemas import DatePart
from xlr8.services import dates


def parts(names: str) -> list[DatePart]:
    """Turn "year month" into date parts."""
    return [DatePart(name) for name in names.split()]


def test_normalize_parts() -> None:
    """Parts are deduplicated and ordered; none, or timestamp with others, is an error."""
    assert dates.normalize_parts(parts("date year date")) == parts("year date")
    assert dates.normalize_parts(parts("timestamp")) == parts("timestamp")
    for names in ["", "timestamp year"]:
        with pytest.raises(ValueError, match="date part"):
            dates.normalize_parts(parts(names))


@pytest.mark.parametrize(
    ("names", "value", "stored", "shown"),
    [
        ("year", "2026", "2026", "2026"),
        ("month", "3", "03", "March"),
        ("date", "31", "31", "31"),
        ("day", " friday ", "Friday", "Friday"),
        ("year month", "2026-3", "2026-03", "March 2026"),
        ("month date", "2-29", "02-29", "29 February"),
        ("year date", "2026-05", "2026-05", "5 2026"),
        ("month day", "12 Friday", "12 Friday", "Friday, December"),
        ("year month date", "2026-12-25", "2026-12-25", "25 December 2026"),
        ("year month date day", "2026-12-25", "2026-12-25 Friday", "Friday, 25 December 2026"),
        ("year month date day", "2026-12-25 FRIDAY", "2026-12-25 Friday", "Friday, 25 December 2026"),
        ("timestamp", "2026-12-25 14:30", "2026-12-25T14:30:00", "2026-12-25 14:30:00"),
        ("timestamp", "2026-12-25T14:30:05", "2026-12-25T14:30:05", "2026-12-25 14:30:05"),
    ],
)
def test_parse_and_format(names: str, value: str, stored: str, shown: str) -> None:
    """Values are stored in one form, which parses to itself, and shown in another."""
    assert dates.parse_date(value, parts(names)) == stored
    assert dates.parse_date(stored, parts(names)) == stored
    assert dates.format_date(stored, parts(names)) == shown


@pytest.mark.parametrize(
    ("names", "value", "expected"),
    [
        ("year", "26", "YYYY"),
        ("month", "13", "MM"),
        ("date", "0", "DD"),
        ("day", "Fri", "Monday-Sunday"),
        ("year month", "2026", "YYYY-MM"),
        ("year month", "2026-12-25", "YYYY-MM"),
        ("month date", "2-30", "MM-DD"),
        ("month day", "12", "MM Monday-Sunday"),
        ("year month date", "2026-02-29", "YYYY-MM-DD"),
        ("year month date day", "2026-12-25 Monday", "YYYY-MM-DD Monday-Sunday"),
        ("timestamp", "2026-12-25", "YYYY-MM-DD HH:MM:SS"),
        ("timestamp", "2026-12-25 25:00", "YYYY-MM-DD HH:MM:SS"),
    ],
)
def test_parse_invalid(names: str, value: str, expected: str) -> None:
    """Impossible, incomplete and too detailed values are errors that say what is expected."""
    with pytest.raises(ValueError, match=f"expected {expected}$"):
        dates.parse_date(value, parts(names))


def test_format_invalid() -> None:
    """A bad value in the CSV is shown as is."""
    assert dates.format_date("oops", parts("year")) == "oops"
