"""Shared v0.1 profile validation. No data persistence or external services."""

from collections.abc import Iterable, Mapping
from math import isfinite
from typing import NamedTuple

Row = Mapping[str, object]


class Sample(NamedTuple):
    index: int
    time_h: float
    row: Row


def error(row: int, field: str, code: str) -> ValueError:
    """Callers use fixed field names and codes only."""
    return ValueError(f"row {row} {field} {code}")


def number(value: object, row: int, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise error(row, field, "INVALID_NUMBER")
    try:
        result = float(value)
    except (ValueError, OverflowError):
        result = None
    if result is None:
        raise error(row, field, "INVALID_NUMBER")
    if not isfinite(result):
        raise error(row, field, "NONFINITE")
    return result


def hours(value: object, row: int, unit: str = "h") -> float:
    if unit not in ("min", "h"):
        raise error(row, "time_unit", "UNKNOWN")
    time = number(value, row, "time_h")
    if time < 0:
        raise error(row, "time_h", "INVALID_TIME")
    return time / 60 if unit == "min" else time


def profile(rows: Iterable[Row], required: tuple[str, ...]) -> tuple[str, list[Sample]]:
    """Validate one curve in input order, including non-observed rows."""
    if not isinstance(rows, Iterable) or isinstance(rows, (Mapping, str, bytes)):
        raise error(1, "row", "INVALID_ROW")
    samples: list[Sample] = []
    profile_id = ""
    for index, row in enumerate(rows, 1):
        if not isinstance(row, Mapping):
            raise error(index, "row", "INVALID_ROW")
        for field in ("profile_id", "time_h", *required):
            if field not in row:
                raise error(index, field, "MISSING_FIELD")
        name = row["profile_id"]
        if not isinstance(name, str) or not name.strip():
            raise error(index, "profile_id", "INVALID_ID")
        if samples and name != profile_id:
            raise error(index, "profile_id", "MIXED_PROFILES")
        profile_id = name
        time = hours(row["time_h"], index)
        if samples and time <= samples[-1].time_h:
            raise error(index, "time_h", "INVALID_TIME")
        samples.append(Sample(index, time, row))
    if not samples:
        raise error(1, "profile_id", "EMPTY_PROFILE")
    return profile_id, samples
