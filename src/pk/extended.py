"""Opt-in PK-02 integration, with explicit interpolation and BLQ policies."""

from collections.abc import Iterable, Mapping
from math import exp, expm1, fsum, isfinite, log, log1p

from ..core import error, number, profile
from . import analyze

_CONC = "concentration_ng_ml"
_AREA = "auc_first_last_ng_h_ml"
_LAST = "auc_last_ng_h_ml"
_MOMENT = "aumc_last_ng_h2_ml"
_METHODS = ("linear", "log", "linear_up_log_down")
_POLICIES = ("strict", "zero", "half_lloq")


def _log_ratio(a: float, b: float) -> float:
    if abs(b - a) <= a * 0.5:
        return log1p((b - a) / a)
    return log(b) - log(a)


def _exp_mean(a: float, b: float) -> tuple[float, float]:
    """Mean concentration and concentration-weighted fraction along interval."""
    if a == b:
        return a, 0.5
    k = abs(_log_ratio(a, b))
    if k == 0:
        return a, 0.5
    w = -expm1(-k) / k
    # Avoid cancellation in the first moment of nearly constant profiles.
    if k < 0.05:
        fraction = 0.5 - k / 12 + k**3 / 720 - k**5 / 30240
    else:
        fraction = 1 / k - exp(-k) / (-expm1(-k))
    return max(a, b) * w, fraction if a > b else 1 - fraction


def _at(a: float, b: float, f: float, logarithmic: bool) -> float:
    if f == 0:
        return a
    if f == 1:
        return b
    if logarithmic:
        return exp(log(a) * (1 - f) + log(b) * f)
    return a * (1 - f) + b * f


def _integrate(points: list[tuple[float, float | None]], start: float, end: float,
               method: str) -> tuple[float | None, float | None, str | None, list[int]]:
    if start < points[0][0] or end > points[-1][0]:
        return None, None, "OUTSIDE_OBSERVED_RANGE", []
    if start >= end:
        reason = "BLQ_OR_MISSING" if any(c is None for t, c in points if t == start) else "INSUFFICIENT_POINTS"
        return None, None, reason, []
    areas, moments, fallbacks = [], [], []
    for i, ((t0, c0), (t1, c1)) in enumerate(zip(points, points[1:]), 2):
        left, right = max(start, t0), min(end, t1)
        if left >= right:
            continue
        if c0 is None or c1 is None:
            return None, None, "BLQ_OR_MISSING", fallbacks
        wants_log = method == "log" or (method == "linear_up_log_down" and c1 < c0)
        logarithmic = wants_log and c0 > 0 and c1 > 0 and c0 != c1
        if wants_log and (c0 == 0 or c1 == 0):
            fallbacks.append(i)
        dt = right - left
        a = _at(c0, c1, (left - t0) / (t1 - t0), logarithmic)
        b = _at(c0, c1, (right - t0) / (t1 - t0), logarithmic)
        if logarithmic:
            mean, fraction = _exp_mean(a, b)
            area = mean * dt
            moment = area * (left + dt * fraction)
        else:
            area = (a * 0.5 + b * 0.5) * dt
            # Conventional NCA trapezoid for the moment curve t*C.
            moment = (left * a * 0.5 + right * b * 0.5) * dt
        areas.append(area)
        moments.append(moment)
    try:
        area = fsum(areas)
    except OverflowError:
        area = float("inf")
    try:
        moment = fsum(moments)
    except OverflowError:
        moment = float("inf")
    return (area if isfinite(area) else None, moment if isfinite(moment) else None,
            None, fallbacks)


def analyze_extended(
    rows: Iterable[Mapping[str, object]], method: str = "linear",
    *, partial_auc: Iterable[tuple[float, float]] = (),
    blq_before: str = "strict", blq_between: str = "strict",
    blq_after: str = "strict", lloq_ng_ml: float | None = None,
) -> dict[str, object]:
    """Single dose at t=0. No extrapolation or missing-value interpolation.

    Peak remains based on original observations. AUClast and AUMClast use
    [0, last positive observed concentration]. First-last and partial AUC
    use named bounds, and require each overlapping segment to be available.
    BLQ substitution affects integration only, never the quantifiable endpoint.
    """
    if method not in _METHODS:
        raise error(1, "method", "UNSUPPORTED_METHOD")
    policies = {"before": blq_before, "between": blq_between, "after": blq_after}
    for key, policy in policies.items():
        if policy not in _POLICIES:
            raise error(1, "blq_" + key, "UNSUPPORTED_POLICY")
    if lloq_ng_ml is not None:
        lloq_ng_ml = number(lloq_ng_ml, 1, "lloq_ng_ml")
        if lloq_ng_ml <= 0:
            raise error(1, "lloq_ng_ml", "INVALID_LLOQ")
    bounds = []
    if not isinstance(partial_auc, Iterable) or isinstance(partial_auc, (str, bytes, Mapping)):
        raise error(1, "partial_auc", "INVALID_BOUNDS")
    for i, pair in enumerate(partial_auc, 1):
        if not isinstance(pair, (tuple, list)) or len(pair) != 2:
            raise error(i, "partial_auc", "INVALID_BOUNDS")
        start, end = (number(v, i, "partial_auc") for v in pair)
        if start < 0 or end <= start:
            raise error(i, "partial_auc", "INVALID_BOUNDS")
        bounds.append((start, end))

    _, samples = profile(rows, (_CONC, "status"))
    base = analyze([s.row for s in samples])
    metrics = base["metrics"]
    settings = base["settings"]
    reasons = settings["missing_reasons"]
    reasons.pop(_AREA, None)
    warnings = [w for w in base["warnings"]
                if w not in ("BLQ_OR_MISSING", "INSUFFICIENT_POINTS", "AREA_OVERFLOW")]
    details = settings["warning_details"]
    quant = [s.index for s in samples if s.row["status"] == "observed"
             and number(s.row[_CONC], s.index, _CONC) > 0]
    points = []
    substitutions = []
    for i, t, row in samples:
        status = row["status"]
        c = number(row[_CONC], i, _CONC) if status == "observed" else None
        if status == "blq" and quant:
            location = "before" if i < quant[0] else "after" if i > quant[-1] else "between"
            policy = policies[location]
            if policy == "zero":
                c = 0.0
            elif policy == "half_lloq":
                raw = row.get("lloq_ng_ml")
                used = lloq_ng_ml if raw in (None, "") else number(raw, i, "lloq_ng_ml")
                if used is not None and used <= 0:
                    raise error(i, "lloq_ng_ml", "INVALID_LLOQ")
                if used is not None:
                    c = used * 0.5
                else:
                    details.append(dict(row=i, field="lloq_ng_ml", code="LLOQ_REQUIRED"))
            if c is not None:
                substitutions.append(dict(row=i, location=location, policy=policy,
                                          concentration_ng_ml=c))
        points.append((t, c))

    fallback_rows = set()

    def calculate(key: str, a: float, b: float, moment_key: str | None = None) -> None:
        area, moment, reason, fallbacks = _integrate(points, a, b, method)
        fallback_rows.update(fallbacks)
        metrics[key] = area
        if area is None:
            reasons[key] = reason or "AREA_OVERFLOW"
        if moment_key is not None:
            metrics[moment_key] = moment
            if moment is None:
                reasons[moment_key] = reason or "MOMENT_OVERFLOW"

    first, last = points[0][0], points[-1][0]
    calculate(_AREA, first, last)
    tlast = samples[quant[-1] - 1].time_h if quant else None
    metrics["tlast_h"] = tlast
    if tlast is None:
        for key in ("tlast_h", _LAST, _MOMENT):
            metrics[key] = None
            reasons[key] = "NO_POSITIVE_OBSERVATIONS"
    elif first != 0:
        for key in (_LAST, _MOMENT):
            metrics[key] = None
            reasons[key] = "DOSE_TIME_NOT_OBSERVED"
    else:
        calculate(_LAST, 0, tlast, _MOMENT)
    partial_bounds = {}
    for i, (a, b) in enumerate(bounds, 1):
        key = f"partial_auc_{i}_ng_h_ml"
        partial_bounds[key] = [a, b]
        calculate(key, a, b)

    for i in sorted(fallback_rows):
        details.append(dict(row=i, field=_CONC, code="LOG_ZERO_LINEAR"))
    warnings.extend(d["code"] for d in details)
    warnings.extend(reasons.values())
    base["warnings"] = list(dict.fromkeys(warnings))
    settings.update(method=method, integration_version="PK-02.1",
                    first_last_bounds_h=[first, last], auc_last_bounds_h=[0, tlast],
                    partial_bounds_h=partial_bounds, extrapolation="none",
                    log_zero_policy="linear", blq_policies=policies,
                    blq_substitutions=substitutions, missing_policy="strict",
                    default_lloq_ng_ml=lloq_ng_ml,
                    moment_method="trapezoidal_tC_or_log_integral")
    return base
