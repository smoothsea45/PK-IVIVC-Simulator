import csv
from copy import deepcopy
from pathlib import Path

import pytest

from src import pk


def curve(*values):
    return [
        dict(profile_id="SYN", time_h=i + 1, concentration_ng_ml=c, status="observed")
        for i, c in enumerate(values)
    ]


AREA = "auc_first_last_ng_h_ml"


def test_synthetic_csv():
    path = Path(__file__).resolve().parents[2] / "examples/synthetic/pk.csv"
    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    original = deepcopy(rows)
    result = pk.analyze(rows)
    assert result["metrics"] == pytest.approx(
        {"cmax_ng_ml": 4, "tmax_h": 1, AREA: 8}, abs=1e-9, rel=0
    )
    assert result["profile_id"] == "SYN-PK"
    assert result["warnings"] == []
    assert rows == original


def test_tie_no_extrapolation_and_last_zero():
    assert pk.analyze(curve(4, 4, 0))["metrics"] == {
        "cmax_ng_ml": 4, "tmax_h": 1, AREA: 6
    }


@pytest.mark.parametrize("status", ["blq", "missing"])
@pytest.mark.parametrize("pos", [0, 1, 2])
def test_incomplete_curve(status, pos):
    rows = curve(1, 3, 2)
    rows[pos].update(status=status, concentration_ng_ml="")
    result = pk.analyze(rows)
    assert result["metrics"][AREA] is None
    assert result["metrics"]["cmax_ng_ml"] == (2 if pos == 1 else 3)
    assert AREA in result["settings"]["missing_reasons"]


def test_no_observations():
    rows = curve(None)
    rows[0]["status"] = "blq"
    result = pk.analyze(rows)
    assert all(v is None for v in result["metrics"].values())
    assert result["settings"]["missing_reasons"].keys() == result["metrics"].keys()


def test_one_point():
    assert pk.analyze(curve(3))["metrics"] == {
        "cmax_ng_ml": 3, "tmax_h": 1, AREA: None
    }


def test_zero_curve():
    result = pk.analyze(curve(0, 0))
    assert result["metrics"][AREA] == 0
    assert result["warnings"]


@pytest.mark.parametrize("field,value", [
    ("time_h", 1), ("time_h", 0), ("time_h", -1), ("time_h", "inf"),
    ("profile_id", "other"), ("status", "bad"),
    ("concentration_ng_ml", "nan"), ("concentration_ng_ml", ""),
    ("concentration_ng_ml", False), ("concentration_ng_ml", -1),
    ("concentration_ng_ml", "SYN_INVALID"),
])
def test_bad_input(field, value):
    rows = curve(1, 2)
    rows[1][field] = value
    with pytest.raises(ValueError, match=f"row 2 {field}") as error:
        pk.analyze(rows)
    assert "SYN_INVALID" not in str(error.value)


def test_missing_field_and_invalid_call():
    with pytest.raises(ValueError, match="profile_id"):
        pk.analyze([])
    with pytest.raises(ValueError, match="method"):
        pk.analyze(curve(1), method="log")
    rows = curve(1)
    del rows[0]["status"]
    with pytest.raises(ValueError, match="row 1 status"):
        pk.analyze(rows)


def test_peak_of_mean_is_not_mean_of_peaks():
    peaks = [pk.analyze(curve(*v))["metrics"]["cmax_ng_ml"]
             for v in [(0, 8, 2), (0, 2, 8), (0, 5, 5)]]
    assert (peaks[0] + peaks[1]) / 2 == 8
    assert peaks[2] == 5


@pytest.mark.parametrize("status", ["blq", "missing"])
def test_unobserved_concentration_must_be_blank(status):
    rows = curve(1, 2)
    rows[1]["status"] = status
    with pytest.raises(ValueError, match="row 2 concentration_ng_ml EXPECTED_BLANK"):
        pk.analyze(rows)
