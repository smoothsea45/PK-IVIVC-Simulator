"""VAL-01. Expected values come only from REFERENCE.md, fixed before this file.

Known defects stay visible as strict xfail: fixing the engine makes them fail
here until the marker is removed. Synthetic inputs only.
"""
import csv
import traceback
from collections import Counter
from copy import deepcopy
from fractions import Fraction as F
from math import isfinite
from pathlib import Path

import pytest

from src import dissolution, pk
from src.dissolution.offline_input import parse_tsv

ROOT = Path(__file__).resolve().parents[2]
CMAX, TMAX, AUC = "cmax_ng_ml", "tmax_h", "auc_first_last_ng_h_ml"


def near(actual, expected):
    """REFERENCE.md: 1e-12 absolute or relative. Zero and null match exactly."""
    if expected is None or expected == 0:
        return actual == expected and type(actual) is not bool
    return (actual is not None and isfinite(actual)
            and abs(actual - float(expected)) <= 1e-12 * max(1, abs(float(expected))))


def pk_rows(*points):
    return [dict(profile_id="VAL", time_h=t,
                 concentration_ng_ml=None if c in ("blq", "missing") else c,
                 status=c if c in ("blq", "missing") else "observed")
            for t, c in points]


def dis_rows(*points, stage="single"):
    return [dict(profile_id="VAL", time_h=t, dissolved_pct=q, stage=stage)
            for t, q in points]


def run(engine, rows, *args):
    before = deepcopy(rows)
    result = engine.analyze(rows, *args)
    assert rows == before
    return result


def places(result):
    return [(d["row"], d["code"]) for d in result["settings"]["warning_details"]]


# PK

@pytest.mark.parametrize("points,cmax,tmax,auc,reason", [
    ([(1, 2), (1.5, 8), (4, 8), (7, 0)], 8, F(3, 2), F(69, 2), {}),
    ([(3, 7)], 7, 3, None, {AUC: "INSUFFICIENT_POINTS"}),
    ([(2, 0), (5, 0)], 0, 2, 0, {}),
    ([(0, "blq"), (1, 6), (2, "missing"), (3, 4)], 6, 1, None, {AUC: "BLQ_OR_MISSING"}),
    ([(0, "blq"), (1, 6), (3, 4)], 6, 1, None, {AUC: "BLQ_OR_MISSING"}),
    ([(0, 2), (1, 6), (3, "missing")], 6, 1, None, {AUC: "BLQ_OR_MISSING"}),
    ([(0, "blq"), (1, "missing")], None, None, None,
     {CMAX: "NO_OBSERVATIONS", TMAX: "NO_OBSERVATIONS", AUC: "BLQ_OR_MISSING"}),
    ([(0, 1e308), (0.5, 1e308)], 1e308, 0, 5e307, {}),
])
def test_pk_reference(points, cmax, tmax, auc, reason):
    result = run(pk, pk_rows(*points))
    metrics = result["metrics"]
    assert near(metrics[CMAX], cmax) and near(metrics[TMAX], tmax) and near(metrics[AUC], auc)
    assert result["settings"]["missing_reasons"] == reason
    assert set(reason.values()) <= set(result["warnings"])
    assert ("ALL_OBSERVED_ZERO" in result["warnings"]) is (cmax == 0)
    assert places(result) == [(i, c.upper()) for i, (_, c) in enumerate(points, 1)
                              if c in ("blq", "missing")]


def test_pk_area_out_of_range_is_not_returned():
    result = run(pk, pk_rows((0, 1e308), (2, 1e308)))
    assert result["metrics"][AUC] is None
    assert result["settings"]["missing_reasons"][AUC]


def test_pk_negative_concentration():
    with pytest.raises(ValueError, match="^row 1 concentration_ng_ml NEGATIVE_CONCENTRATION$"):
        run(pk, pk_rows((1, -2)))


def test_pk_mean_curve_differs_from_mean_of_subjects():
    a, b, mean = ([run(pk, pk_rows(*enumerate(c)))["metrics"][k] for k in (CMAX, TMAX, AUC)]
                  for c in ([0, 10, 0, 0], [0, 0, 6, 0], [0, 5, 3, 0]))
    assert all(map(near, a, (10, 1, 10))) and all(map(near, b, (6, 2, 6)))
    assert all(near((x + y) / 2, e) for x, y, e in zip(a, b, (8, F(3, 2), 8)))
    assert all(map(near, mean, (5, 1, 8)))


# Dissolution

@pytest.mark.parametrize("points,t50,reason,warned", [
    ([(0, 1), (2, 50), (3, 50)], 2, None, []),
    ([(1, 20), (3, 65)], F(7, 3), None, []),
    ([(0, 1), (2, 49)], None, "NOT_REACHED", []),
    ([(1, 51), (2, 50)], None, "FIRST_ABOVE_TARGET", [(2, "DECREASE")]),
    ([(1, 50)], 1, None, []),
    ([(0, 0), (2, 80), (3, 30), (4, 110), (5, 105)], F(5, 4), None,
     [(3, "DECREASE"), (4, "OUT_OF_RANGE"), (5, "DECREASE"), (5, "OUT_OF_RANGE")]),
    ([(0, -10), (2, 110)], 1, None, [(1, "OUT_OF_RANGE"), (2, "OUT_OF_RANGE")]),
    ([(0, 0), (2, 20), (4, 60)], F(7, 2), None, []),
    ([(0, 0), (4, 60)], F(10, 3), None, []),
])
def test_dissolution_reference(points, t50, reason, warned):
    result = run(dissolution, dis_rows(*points))
    assert near(result["metrics"]["t50_h"], t50)
    assert result["settings"]["missing_reasons"].get("t50_h") == reason
    assert sorted(places(result)) == warned
    assert set(result["warnings"]) == {code for _, code in warned}


def test_minutes_converted_once():
    rows = parse_tsv("time (min)\tVAL\n60\t20\n180\t65", time_unit="min")["VAL"]
    assert [r["time_h"] for r in rows] == [1, 3]
    assert near(run(dissolution, rows)["metrics"]["t50_h"], F(7, 3))


@pytest.mark.parametrize("stage", ["single", "buffer"])
def test_transfer_boundary(stage):
    rows = dis_rows((0, 0), (2, 20), (4, 60), stage=stage)
    before = deepcopy(rows)
    last = dissolution.buffer_view(rows, 2)[-1]
    assert rows == before
    assert near(last["elapsed_h"], 2) and near(last["delta_pct_points"], 40)
    last = dissolution.buffer_view([rows[0], rows[2]], 2)[-1]
    assert near(last["elapsed_h"], 2) and last["delta_pct_points"] is None


def test_vessel_mean_differs_from_mean_curve():
    a, b, mean = (run(dissolution, dis_rows(*enumerate(c)))["metrics"]["t50_h"]
                  for c in ([0, 100, 100], [0, 0, 60], [0, 50, 80]))
    assert near(a, F(1, 2)) and near(b, F(11, 6)) and near((a + b) / 2, F(7, 6))
    assert near(mean, 1)


def test_adjacent_targets_stay_separate():
    result = run(dissolution, dis_rows((0, 0), (2, 100)), (50, 50.00001))
    assert len(result["metrics"]) == 2
    assert near(result["metrics"]["t50_h"], 1)


@pytest.mark.xfail(strict=True, reason="VAL-20261230-001: q-q0 overflows, returns t=0")
def test_extreme_interpolation():
    result = run(dissolution, dis_rows((0, -1e308), (1, 1e308)))
    assert near(result["metrics"]["t50_h"], F(1, 2))


@pytest.mark.xfail(strict=True, reason="VAL-20261230-001: delta overflows to inf")
def test_extreme_delta_is_not_returned_as_success():
    # Derived from the common rule in REFERENCE.md: no nonfinite success.
    try:
        view = dissolution.buffer_view(dis_rows((0, -1e308), (1, 1e308)), 0)
    except ValueError:
        return
    assert view[-1]["delta_pct_points"] is None or isfinite(view[-1]["delta_pct_points"])


# Common

MARK = "SYN-MARKER-7319"
VALUE = {pk: "concentration_ng_ml", dissolution: "dissolved_pct"}
BAD = [("profile_id", MARK, "MIXED_PROFILES"),
       *[("time_h", t, "INVALID_TIME") for t in (1, 0, -1)],
       *[(field, v, code) for field in ("time_h", "value") for v, code in (
           (float("nan"), "NONFINITE"), (float("inf"), "NONFINITE"),
           (float("-inf"), "NONFINITE"), (MARK, "INVALID_NUMBER"), ([MARK], "INVALID_NUMBER"))]]


@pytest.mark.parametrize("engine", [pk, dissolution], ids=["pk", "dissolution"])
@pytest.mark.parametrize("field,value,code", BAD)
def test_rejects_with_fixed_code_only(engine, field, value, code):
    field = VALUE[engine] if field == "value" else field
    rows = (pk_rows if engine is pk else dis_rows)((1, 2), (2, 4))
    rows[1][field] = value
    before = repr(rows)
    with pytest.raises(ValueError) as caught:
        engine.analyze(rows)
    assert str(caught.value) == f"row 2 {field} {code}"
    assert MARK not in "".join(traceback.format_exception(caught.value))
    assert repr(rows) == before


@pytest.mark.parametrize("engine", [pk, dissolution], ids=["pk", "dissolution"])
def test_empty(engine):
    with pytest.raises(ValueError, match="EMPTY_PROFILE$"):
        engine.analyze([])


@pytest.mark.xfail(strict=True, reason="VAL-20261230-001: raw value stays in __context__")
@pytest.mark.parametrize("engine", [pk, dissolution], ids=["pk", "dissolution"])
def test_exception_chain_holds_no_raw_value(engine):
    rows = (pk_rows if engine is pk else dis_rows)((MARK, 2))
    with pytest.raises(ValueError) as caught:
        engine.analyze(rows)
    error, chain = caught.value, []
    while error:
        chain.append(str(error))
        error = error.__cause__ or error.__context__
    assert MARK not in " ".join(chain)


def test_registry_has_no_validation_pairs():
    with (ROOT / "registers/links.csv").open(encoding="utf-8", newline="") as stream:
        links = list(csv.DictReader(stream))
    # D14: hold outranks the exploratory role.
    groups = Counter("hold" if r["review_status"] == "hold" else r["analysis_role"] for r in links)
    assert groups == {"hold": 4, "exploratory": 4}
    assert not [r for r in links if r["review_status"] == "reviewed"
                and r["match_level"] == "same_batch" and r["analysis_role"] == "validation"]
    usable = [r["pk_profile_id"] for r in links if r["review_status"] == "reviewed"]
    assert (len(usable), len(set(usable))) == (4, 2)


@pytest.mark.parametrize("name,engine,args,expected", [
    ("pk", pk, (), {CMAX: 4, TMAX: 1, AUC: 8}),
    ("dissolution", dissolution, ((50, 90),), {"t50_h": 3, "t90_h": None}),
])
def test_register_v01_to_v05(name, engine, args, expected):
    with (ROOT / f"examples/synthetic/{name}.csv").open(encoding="utf-8", newline="") as stream:
        metrics = run(engine, list(csv.DictReader(stream)), *args)["metrics"]
    assert metrics.keys() == expected.keys()
    assert all(near(metrics[k], v) for k, v in expected.items())
