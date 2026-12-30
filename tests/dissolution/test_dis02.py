from copy import deepcopy

import pytest

from src.dissolution.observed import summarize, transfer_analysis


def curve(*points):
    return [dict(profile_id="SYN", time_h=t, dissolved_pct=q, stage="single")
            for t, q in points]


def test_reference():
    rows = curve((0, 0), (2, 20), (4, 80))
    snapshot = deepcopy(rows)
    r = summarize(rows, query_times_h=[0, 3, 4, 5])
    m = r["metrics"]
    for key, expected in dict(auc_pct_h=120, de_pct=30, mdt_h=2.5, vdt_h2=0.75,
                              max_rate_pct_points_per_h=30, max_rate_midpoint_h=3,
                              t80_minus_t20_h=2).items():
        assert m[key] == pytest.approx(expected, abs=1e-9)
    assert m["t90_minus_t10_h"] is None
    assert [q["dissolved_pct"] for q in r["queries"]] == [0, 50, 80, None]
    assert [s["rate_pct_points_per_h"] for s in r["intervals"]] == [10, 30]
    assert rows == snapshot


def test_clipped_window():
    r = summarize(curve((0, 0), (2, 20), (4, 80)), start_h=1, end_h=3,
                  query_times_h=[0, 1, 2.5, 3, 4])
    m = r["metrics"]
    assert m["auc_pct_h"] == 50
    assert m["de_pct"] == 25
    assert m["mdt_h"] == 2.25
    assert m["vdt_h2"] == 0.1875
    assert [q["dissolved_pct"] for q in r["queries"]] == [None, 10, 35, 50, None]


def test_nonzero_start_initial_release_excluded():
    m = summarize(curve((3, 20), (5, 40), (9, 60)))["metrics"]
    assert m["auc_pct_h"] == 260
    assert m["mdt_h"] == 5.5
    assert m["vdt_h2"] == 2.25


def test_decrease_outlier_and_window_scope():
    rows = curve((0, 0), (1, 110), (2, 100), (3, 105))
    r = summarize(rows)
    assert r["warnings"] == ["OUT_OF_RANGE", "DECREASE"]
    assert r["metrics"]["mdt_h"] is None
    assert r["metrics"]["vdt_h2"] is None
    assert r["metrics"]["q_end_pct"] == 105
    assert r["intervals"][1]["rate_pct_points_per_h"] == -10
    assert summarize(rows, start_h=2)["metrics"]["mdt_h"] == 2.5


def test_flat_and_single():
    flat = summarize(curve((0, 5), (2, 5)))
    assert flat["metrics"]["de_pct"] == 5
    assert flat["settings"]["missing_reasons"]["mdt_h"] == "ZERO_INCREMENT"
    one = summarize(curve((3, 50)), query_times_h=[3])
    assert one["queries"][0]["dissolved_pct"] == 50
    assert one["settings"]["missing_reasons"]["auc_pct_h"] == "INSUFFICIENT_POINTS"


@pytest.mark.parametrize("kwargs", [
    {"start_h": -1}, {"end_h": 5}, {"start_h": 2, "end_h": 1},
    {"start_h": 2, "end_h": 2}, {"query_times_h": "3"}, {"query_times_h": [float("nan")]},
])
def test_invalid_window(kwargs):
    with pytest.raises(ValueError):
        summarize(curve((0, 0), (4, 80)), **kwargs)


def test_transfer_measured_and_unmeasured():
    rows = curve((0, 0), (2, 20), (3, 60), (4, 100))
    snapshot = deepcopy(rows)
    r = transfer_analysis(rows, transfer_h=2, remaining_basis=True)
    assert r["curve"][1] == dict(time_h=3, elapsed_h=1, dissolved_pct=60,
                                 delta_pct_points=40, remaining_pct=50)
    assert r["curve"][-1]["remaining_pct"] == 100
    r = transfer_analysis(rows, transfer_h=2.5, remaining_basis=True)
    assert r["curve"][0]["elapsed_h"] == .5
    assert r["curve"][0]["remaining_pct"] is None
    assert r["curve"][0]["remaining_reason"] == "NO_TRANSFER_OBSERVATION"
    assert transfer_analysis(rows)["curve"] == []
    assert rows == snapshot


@pytest.mark.parametrize("baseline", [-1, 100, 105])
def test_transfer_invalid_baseline(baseline):
    r = transfer_analysis(curve((2, baseline), (4, 110)), transfer_h=2, remaining_basis=True)
    assert r["curve"][-1]["delta_pct_points"] == 110-baseline
    assert r["curve"][-1]["remaining_pct"] is None
    assert r["curve"][-1]["remaining_reason"] == "INVALID_BASELINE"


def test_transfer_default_and_time_bounds():
    rows = curve((2, 20), (4, 80))
    assert "remaining_pct" not in transfer_analysis(rows, transfer_h=2)["curve"][0]
    for ts in (-1, 5):
        with pytest.raises(ValueError, match="transfer_h"):
            transfer_analysis(rows, transfer_h=ts)


def test_isotonic_optional_unbounded_and_unchanged():
    from src.dissolution.observed import isotonic_view

    rows = curve((0, -2), (1, 40), (2, 65), (3, 63), (4, 105))
    snapshot = deepcopy(rows)
    r = isotonic_view(rows)
    assert [p["adjusted_pct"] for p in r["curve"]] == [-2, 40, 64, 64, 105]
    assert [p["observed_pct"] for p in r["curve"]] == [-2, 40, 65, 63, 105]
    assert r["settings"]["replaces_observations"] is False
    assert rows == snapshot
    assert summarize(rows)["metrics"]["mdt_h"] is None


def test_isotonic_pooling_multiple_blocks():
    from src.dissolution.observed import isotonic_view

    r = isotonic_view(curve((0, 80), (1, 40), (3, 10)))
    assert [p["adjusted_pct"] for p in r["curve"]] == pytest.approx([130/3]*3)


def test_numeric_range_guard():
    rows = curve((0, -1e308), (1, 1e308))
    with pytest.raises(ValueError, match="NUMERIC_RANGE"):
        summarize(rows)
    result = transfer_analysis(rows, transfer_h=0)
    assert result["curve"][-1]["delta_pct_points"] is None
    assert result["curve"][-1]["delta_reason"] == "NUMERIC_RANGE"
