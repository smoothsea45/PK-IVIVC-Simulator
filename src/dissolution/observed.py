"""DIS-02: observed curve summaries. No extrapolation or smoothing.

Time is measured from test start, even for a restricted observation window.
MDT and VDT describe only the increments within that window and use the
specified midpoint convention (discrete weighted population variance).
"""
from bisect import bisect_left
from collections.abc import Iterable
from math import fsum, isfinite

from ..core import Row, error, number
from . import _first, _points


def _result(profile_id: str, details: list[dict]) -> dict:
    return dict(schema_version="0.1", profile_id=profile_id, metrics={},
                warnings=list(dict.fromkeys(d["code"] for d in details)),
                settings=dict(method="linear", warning_details=details,
                              missing_reasons={}))


def _at(points: list[tuple[float, float]], times: list[float], t: float) -> float:
    i = bisect_left(times, t)
    if i < len(times) and times[i] == t:
        return points[i][1]
    t0, q0 = points[i - 1]
    t1, q1 = points[i]
    w = (t - t0) / (t1 - t0)
    return (1 - w) * q0 + w * q1


def _set(result: dict, key: str, value: float | None, reason: str = "") -> None:
    if value is not None and not isfinite(value):
        value, reason = None, "NUMERIC_RANGE"
    result["metrics"][key] = value
    if value is None:
        result["settings"]["missing_reasons"][key] = reason


def summarize(rows: Iterable[Row], *, start_h: float | None = None,
              end_h: float | None = None,
              query_times_h: Iterable[float] = ()) -> dict:
    """Summarize a window within the measured domain.

    No implicit point at time zero. Optional boundary interpolation is linear.
    Q queries outside the chosen window return null. A single observed point
    supports Q but has no interval-based metrics. Rates are interval averages.
    """
    profile_id, points, details = _points(rows)
    result = _result(profile_id, details)
    times = [p[0] for p in points]
    start = times[0] if start_h is None else number(start_h, 1, "start_h")
    end = times[-1] if end_h is None else number(end_h, 1, "end_h")
    if not times[0] <= start <= times[-1]:
        raise error(1, "start_h", "OUT_OF_RANGE")
    if not times[0] <= end <= times[-1]:
        raise error(1, "end_h", "OUT_OF_RANGE")
    if end < start or (end == start and (start_h is not None or end_h is not None)):
        raise error(1, "end_h", "NONPOSITIVE_WINDOW")
    result["settings"].update(start_h=start, end_h=end, moment_method="increment_midpoint",
                              time_origin="test_start", moment_scope="observed_window")
    clipped = [(start, _at(points, times, start))]
    clipped.extend((t, q) for t, q in points if start < t < end)
    if end > start:
        clipped.append((end, _at(points, times, end)))

    result["queries"] = []
    if isinstance(query_times_h, (str, bytes)) or not isinstance(query_times_h, Iterable):
        raise error(1, "query_times_h", "INVALID_TIMES")
    for i, value in enumerate(query_times_h, 1):
        t = number(value, i, "query_times_h")
        q = _at(points, times, t) if start <= t <= end else None
        result["queries"].append(dict(time_h=t, dissolved_pct=q,
                                      reason=None if q is not None else "OUTSIDE_WINDOW"))

    intervals = []
    for (t0, q0), (t1, q1) in zip(clipped, clipped[1:]):
        dt = t1 - t0
        dq = q1 - q0
        rate = dq / dt
        if not isfinite(dq) or not isfinite(rate):
            raise error(1, "intervals", "NUMERIC_RANGE")
        intervals.append(dict(start_h=t0, end_h=t1, midpoint_h=t0+dt/2,
                              delta_pct_points=dq, rate_pct_points_per_h=rate))
    result["intervals"] = intervals
    _set(result, "q_start_pct", clipped[0][1])
    _set(result, "q_end_pct", clipped[-1][1])
    _set(result, "duration_h", end-start)
    for lo, hi in ((10, 90), (20, 80)):
        low, low_reason = _first(clipped, lo)
        high, high_reason = _first(clipped, hi)
        _set(result, f"t{hi}_minus_t{lo}_h", high-low if low is not None and high is not None else None,
             low_reason or high_reason)

    if not intervals:
        for key in ("auc_pct_h", "de_pct", "mdt_h", "vdt_h2",
                    "max_rate_pct_points_per_h", "max_rate_midpoint_h"):
            _set(result, key, None, "INSUFFICIENT_POINTS")
        return result

    try:
        area = fsum((q0 / 2 + q1 / 2) * (t1 - t0)
                    for (t0, q0), (t1, q1) in zip(clipped, clipped[1:]))
    except (OverflowError, ValueError):
        area = None
    if area is None or not isfinite(area):
        raise error(1, "auc_pct_h", "NUMERIC_RANGE")
    _set(result, "auc_pct_h", area)
    _set(result, "de_pct", area / (end-start))
    best = max(intervals, key=lambda item: item["rate_pct_points_per_h"])
    _set(result, "max_rate_pct_points_per_h", best["rate_pct_points_per_h"])
    _set(result, "max_rate_midpoint_h", best["midpoint_h"])
    total = clipped[-1][1] - clipped[0][1]
    if not isfinite(total):
        raise error(1, "mdt_h", "NUMERIC_RANGE")
    if any(item["delta_pct_points"] < 0 for item in intervals):
        for key in ("mdt_h", "vdt_h2"):
            _set(result, key, None, "DECREASE")
    elif total == 0:
        for key in ("mdt_h", "vdt_h2"):
            _set(result, key, None, "ZERO_INCREMENT")
    else:
        weights = [item["delta_pct_points"] / total for item in intervals]
        mean = fsum(w * item["midpoint_h"] for w, item in zip(weights, intervals))
        try:
            variance = fsum(w * (item["midpoint_h"] - mean)**2 for w, item in zip(weights, intervals))
        except OverflowError:
            variance = None
        _set(result, "mdt_h", mean)
        _set(result, "vdt_h2", variance, "NUMERIC_RANGE")
    return result


def transfer_analysis(rows: Iterable[Row], *, transfer_h: float | None = None,
                      remaining_basis: bool = False) -> dict:
    """Use an explicit, observed transfer baseline; never infer from stage.

    No measured boundary means elapsed time only. The optional remaining
    basis is additional release as a percentage of nominal remaining dose.
    """
    profile_id, points, details = _points(rows)
    result = _result(profile_id, details)
    result["settings"].update(transfer_h=None, remaining_basis=remaining_basis)
    result["curve"] = []
    if transfer_h is None:
        _set(result, "transfer_q_pct", None, "UNKNOWN_TRANSFER")
        return result
    ts = number(transfer_h, 1, "transfer_h")
    if not 0 <= ts <= points[-1][0]:
        raise error(1, "transfer_h", "OUT_OF_RANGE")
    result["settings"]["transfer_h"] = ts
    baseline = next((q for t, q in points if t == ts), None)
    _set(result, "transfer_q_pct", baseline, "NO_TRANSFER_OBSERVATION")
    for t, q in points:
        if t < ts:
            continue
        delta = q-baseline if baseline is not None else None
        row = dict(time_h=t, elapsed_h=t-ts, dissolved_pct=q, delta_pct_points=delta)
        if baseline is None:
            row["delta_reason"] = "NO_TRANSFER_OBSERVATION"
        elif not isfinite(delta):
            delta = None
            row.update(delta_pct_points=None, delta_reason="NUMERIC_RANGE")
        if remaining_basis:
            valid = baseline is not None and 0 <= baseline < 100
            row["remaining_pct"] = 100 * (delta / (100-baseline)) if valid and delta is not None else None
            if valid and (row["remaining_pct"] is None or not isfinite(row["remaining_pct"])):
                row.update(remaining_pct=None, remaining_reason="NUMERIC_RANGE")
            elif not valid:
                row["remaining_reason"] = ("NO_TRANSFER_OBSERVATION" if baseline is None
                                           else "INVALID_BASELINE")
        result["curve"].append(row)
    return result


def isotonic_view(rows: Iterable[Row]) -> dict:
    """Optional unweighted nondecreasing least-squares fit (PAVA).

    This derived curve does not replace the observed profile or clip to
    [0, 100]. Range eligibility for IVIVC is a separate decision.
    """
    profile_id, points, details = _points(rows)
    result = _result(profile_id, details)
    result["settings"].update(method="isotonic", weighting="equal_observation",
                              bounds=None, replaces_observations=False)
    # Pool adjacent violating blocks. Each block holds its mean and count.
    blocks: list[tuple[float, int]] = []
    for _, q in points:
        blocks.append((q, 1))
        while len(blocks) > 1 and blocks[-2][0] > blocks[-1][0]:
            b, nb = blocks.pop()
            a, na = blocks.pop()
            n = na + nb
            blocks.append((a*(na/n) + b*(nb/n), n))
    adjusted = [mean for mean, count in blocks for _ in range(count)]
    result["curve"] = [
        dict(time_h=t, observed_pct=q, adjusted_pct=a)
        for (t, q), a in zip(points, adjusted)
    ]
    return result
