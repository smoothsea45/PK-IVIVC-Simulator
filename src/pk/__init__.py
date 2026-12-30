"""Single-profile NCA for the v0.1 PK contract. No I/O."""

from collections.abc import Mapping, Sequence
from math import fsum, isfinite

_CONC = "concentration_ng_ml"
_AUC = "auc_first_last_ng_h_ml"


def _error(row: int, field: str, code: str) -> ValueError:
    return ValueError(f"row {row} {field} {code}")


def _number(value: object, row: int, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise _error(row, field, "INVALID_NUMBER")
    try:
        number = float(value)
    except (ValueError, OverflowError):
        raise _error(row, field, "INVALID_NUMBER") from None
    if not isfinite(number):
        raise _error(row, field, "NONFINITE")
    return number


def analyze(
    rows: Sequence[Mapping[str, object]], method: str = "linear"
) -> dict[str, object]:
    """Return the earliest observed peak and linear area over observed times."""
    if method != "linear":
        raise _error(1, "method", "UNSUPPORTED_METHOD")
    if not rows:
        raise _error(1, "profile_id", "EMPTY_PROFILE")

    profile_id = None
    previous_h = None
    points: list[tuple[float, float]] = []
    warnings: list[str] = []
    for index, row in enumerate(rows, 1):
        if not isinstance(row, Mapping):
            raise _error(index, "row", "INVALID_ROW")
        for field in ("profile_id", "time_h", _CONC, "status"):
            if field not in row:
                raise _error(index, field, "MISSING_FIELD")
        key = row["profile_id"]
        if not isinstance(key, str) or not key.strip():
            raise _error(index, "profile_id", "INVALID_ID")
        if profile_id is not None and key != profile_id:
            raise _error(index, "profile_id", "MIXED_PROFILES")
        profile_id = key
        time_h = _number(row["time_h"], index, "time_h")
        if time_h < 0 or (previous_h is not None and time_h <= previous_h):
            raise _error(index, "time_h", "INVALID_TIME")
        previous_h = time_h
        status = row["status"]
        if status == "observed":
            conc = _number(row[_CONC], index, _CONC)
            if conc < 0:
                raise _error(index, _CONC, "NEGATIVE_CONCENTRATION")
            points.append((time_h, conc))
        elif status in ("blq", "missing"):
            if row[_CONC] not in (None, ""):
                raise _error(index, _CONC, "EXPECTED_BLANK")
            code = "BLQ" if status == "blq" else "MISSING"
            if code not in warnings:
                warnings.append(code)
        else:
            raise _error(index, "status", "INVALID_STATUS")

    metrics: dict[str, float | None] = {"cmax_ng_ml": None, "tmax_h": None, _AUC: None}
    reasons: dict[str, str] = {}
    if points:
        tmax_h, cmax = max(points, key=lambda point: point[1])
        metrics.update(cmax_ng_ml=cmax, tmax_h=tmax_h)
        if cmax == 0:
            warnings.append("ALL_OBSERVED_ZERO")
    else:
        reasons.update(cmax_ng_ml="NO_OBSERVATIONS", tmax_h="NO_OBSERVATIONS")

    if len(points) != len(rows):
        reasons[_AUC] = "BLQ_OR_MISSING"
    elif len(points) < 2:
        reasons[_AUC] = "INSUFFICIENT_POINTS"
    else:
        try:
            area = fsum(
                (t1 - t0) * (c0 * 0.5 + c1 * 0.5)
                for (t0, c0), (t1, c1) in zip(points, points[1:])
            )
        except OverflowError:
            area = float("inf")
        if isfinite(area):
            metrics[_AUC] = area
        else:
            reasons[_AUC] = "AREA_OVERFLOW"
    if reasons:
        warnings.extend(dict.fromkeys(reasons.values()))
    return {
        "schema_version": "0.1",
        "profile_id": profile_id,
        "metrics": metrics,
        "warnings": warnings,
        "settings": {"method": method, "missing_reasons": reasons},
    }
