"""Single-profile NCA for the v0.1 PK contract. No I/O."""

from collections.abc import Mapping, Iterable
from math import fsum, isfinite

from ..core import error as _error, number as _number, profile

_CONC = "concentration_ng_ml"
_AUC = "auc_first_last_ng_h_ml"


def analyze(
    rows: Iterable[Mapping[str, object]], method: str = "linear"
) -> dict[str, object]:
    """Return the earliest observed peak and linear area over observed times."""
    if method != "linear":
        raise _error(1, "method", "UNSUPPORTED_METHOD")
    profile_id, samples = profile(rows, (_CONC, "status"))
    points: list[tuple[float, float]] = []
    warnings: list[str] = []
    details = []
    for index, time_h, row in samples:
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
            details.append(dict(row=index, field="status", code=code))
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

    if len(points) != len(samples):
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
        "settings": {"method": method, "missing_reasons": reasons, "warning_details": details},
    }
