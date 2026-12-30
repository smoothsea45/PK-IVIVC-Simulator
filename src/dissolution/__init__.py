"""DIS-01. Only final cumulative percentages, with no implicit correction."""

from collections.abc import Iterable, Mapping
from math import isfinite

Row = Mapping[str, object]


def _number(value: object, row: int, field: str) -> float:
    if isinstance(value, (int, float, str)) and not isinstance(value, bool):
        try:
            number = float(value)
        except (ValueError, OverflowError):
            pass
        else:
            if isfinite(number):
                return number
    raise ValueError(f"row {row} {field} INVALID_NUMBER")


def _points(rows: Iterable[Row]) -> tuple[str, list[tuple[float, float]], list[str]]:
    points: list[tuple[float, float]] = []
    warnings: list[str] = []
    profile = ""
    for i, row in enumerate(rows, 1):
        if not isinstance(row, Mapping):
            raise ValueError(f"row {i} profile_id INVALID_ROW")
        name = row.get("profile_id")
        if not isinstance(name, str) or not name.strip() or (i > 1 and name != profile):
            raise ValueError(f"row {i} profile_id INVALID_PROFILE")
        profile = name
        stage = row.get("stage")
        if not isinstance(stage, str) or not stage.strip():
            raise ValueError(f"row {i} stage REQUIRED")
        t = _number(row.get("time_h"), i, "time_h")
        q = _number(row.get("dissolved_pct"), i, "dissolved_pct")
        if t < 0 or (points and t <= points[-1][0]):
            raise ValueError(f"row {i} time_h INVALID_ORDER")
        if not 0 <= q <= 100:
            warnings.append(f"row {i} dissolved_pct OUT_OF_RANGE")
        if points and q < points[-1][1]:
            warnings.append(f"row {i} dissolved_pct DECREASE")
        points.append((t, q))
    if not points:
        raise ValueError("row 1 profile_id EMPTY")
    return profile, points, warnings


def _first(points: list[tuple[float, float]], target: float) -> tuple[float | None, str]:
    t0, q0 = points[0]
    if q0 > target:
        return None, "FIRST_ABOVE_TARGET"
    for t, q in points:
        if q == target:
            return t, ""
        if q > target:
            fraction = (target - q0) / (q - q0)
            return t0 + fraction * (t - t0), ""
        t0, q0 = t, q
    return None, "NOT_REACHED"


def analyze(rows: Iterable[Row], targets_pct: Iterable[float] = (50,)) -> dict:
    """First crossings in hours on the original cumulative timeline."""
    profile, points, warnings = _points(rows)
    metrics, reasons = {}, {}
    targets = []
    for i, value in enumerate(targets_pct, 1):
        x = _number(value, i, "targets_pct")
        if not 0 <= x <= 100:
            raise ValueError(f"row {i} targets_pct OUT_OF_RANGE")
        key = f"t{int(x) if x.is_integer() else x}_h"
        if key in metrics:
            raise ValueError(f"row {i} targets_pct DUPLICATE")
        targets.append(x)
        metrics[key], reason = _first(points, x)
        if reason:
            reasons[key] = reason
    if not targets:
        raise ValueError("row 1 targets_pct EMPTY")
    return dict(schema_version="0.1", profile_id=profile, metrics=metrics,
                warnings=warnings, settings=dict(method="linear", targets_pct=targets,
                                                missing_reasons=reasons))


def buffer_view(rows: Iterable[Row], transfer_h: float) -> list[dict]:
    """Elapsed time and additional percentage points at a measured transfer.

    Missing boundary observations yield no delta. Never infer transfer from stage
    labels, reset the original profile or normalize by the remaining dose.
    """
    _, points, _ = _points(rows)
    start = _number(transfer_h, 1, "transfer_h")
    if start < 0 or start > points[-1][0]:
        raise ValueError("row 1 transfer_h OUT_OF_RANGE")
    baseline = next((q for t, q in points if t == start), None)
    return [dict(time_h=t, elapsed_h=t - start, dissolved_pct=q,
                 delta_pct_points=None if baseline is None else q - baseline)
            for t, q in points if t >= start]
