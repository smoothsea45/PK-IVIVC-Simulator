"""DIS-01. Only final cumulative percentages, with no implicit correction."""

from collections.abc import Iterable
from math import isfinite

from ..core import Row, number as _number, profile


def _points(rows: Iterable[Row]) -> tuple[str, list[tuple[float, float]], list[dict]]:
    profile_id, samples = profile(rows, ("stage", "dissolved_pct"))
    points: list[tuple[float, float]] = []
    details = []
    for i, t, row in samples:
        stage = row["stage"]
        if not isinstance(stage, str) or not stage.strip():
            raise ValueError(f"row {i} stage REQUIRED")
        q = _number(row["dissolved_pct"], i, "dissolved_pct")
        if not 0 <= q <= 100:
            details.append(dict(row=i, field="dissolved_pct", code="OUT_OF_RANGE"))
        if points and q < points[-1][1]:
            details.append(dict(row=i, field="dissolved_pct", code="DECREASE"))
        points.append((t, q))
    return profile_id, points, details


def _first(points: list[tuple[float, float]], target: float) -> tuple[float | None, str]:
    t0, q0 = points[0]
    if q0 > target:
        return None, "FIRST_ABOVE_TARGET"
    for t, q in points:
        if q == target:
            return t, ""
        if q > target:
            width = q - q0
            if isfinite(width):
                fraction = (target - q0) / width
            else:
                scale = max(abs(q0), abs(q))
                fraction = (target / scale - q0 / scale) / (q / scale - q0 / scale)
            return t0 + fraction * (t - t0), ""
        t0, q0 = t, q
    return None, "NOT_REACHED"


def analyze(rows: Iterable[Row], targets_pct: Iterable[float] = (50,)) -> dict:
    """First crossings in hours on the original cumulative timeline."""
    profile_id, points, details = _points(rows)
    warnings = list(dict.fromkeys(item["code"] for item in details))
    metrics, reasons = {}, {}
    targets = []
    if isinstance(targets_pct, (str, bytes)) or not isinstance(targets_pct, Iterable):
        raise ValueError("row 1 targets_pct INVALID_TARGETS")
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
    return dict(schema_version="0.1", profile_id=profile_id, metrics=metrics,
                warnings=warnings, settings=dict(method="linear", targets_pct=targets,
                                                warning_details=details, missing_reasons=reasons))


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
    result = []
    for t, q in points:
        if t < start:
            continue
        delta = None if baseline is None else q - baseline
        row = dict(time_h=t, elapsed_h=t - start, dissolved_pct=q,
                   delta_pct_points=delta)
        if delta is not None and not isfinite(delta):
            row.update(delta_pct_points=None, delta_reason="NUMERIC_RANGE")
        result.append(row)
    return result
