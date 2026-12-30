import csv
from copy import deepcopy
from pathlib import Path

import pytest

from src.dissolution import analyze, buffer_view
from src.dissolution.offline_input import parse_tsv


@pytest.fixture
def rows():
    with Path("examples/synthetic/dissolution.csv").open(encoding="utf8") as stream:
        return list(csv.DictReader(stream))


def test_reference(rows):
    original = deepcopy(rows)
    result = analyze(rows, (10, 20, 50, 63.2, 80, 90))
    assert result["metrics"]["t90_h"] is None
    assert result["settings"]["missing_reasons"] == {"t90_h": "NOT_REACHED"}
    for key, expected in zip(("t10_h", "t20_h", "t50_h", "t63.2_h", "t80_h"),
                             (1, 2, 3, 3.44, 4)):
        assert result["metrics"][key] == pytest.approx(expected, abs=1e-9)
    assert rows == original


def test_transfer(rows):
    original = deepcopy(rows)
    view = buffer_view(rows, 2)
    assert view[0]["delta_pct_points"] == 0
    assert view[1] == dict(time_h=4, elapsed_h=2, dissolved_pct=80, delta_pct_points=60)
    missing = buffer_view(rows, 2.5)
    assert missing[0]["elapsed_h"] == 1.5
    assert missing[0]["delta_pct_points"] is None
    with pytest.raises(ValueError, match="OUT_OF_RANGE"):
        buffer_view(rows, -1)
    assert rows == original


def test_preserve_first_crossing_and_outliers(rows):
    rows[0]["dissolved_pct"] = -1
    rows[1]["dissolved_pct"] = 101
    original = deepcopy(rows)
    result = analyze(rows)
    assert result["metrics"]["t50_h"] == 1
    assert result["warnings"] == ["OUT_OF_RANGE", "DECREASE"]
    assert len(result["settings"]["warning_details"]) == 3
    assert rows == original


def test_single_and_plateau(rows):
    assert analyze(rows[-1:])["settings"]["missing_reasons"]["t50_h"] == "FIRST_ABOVE_TARGET"
    rows[2]["dissolved_pct"] = 20
    assert analyze(rows, [20])["metrics"]["t20_h"] == 2


@pytest.mark.parametrize("field,value", [
    ("time_h", -1), ("time_h", 2), ("time_h", 1), ("time_h", "inf"),
    ("profile_id", "other"), ("stage", ""), ("dissolved_pct", None),
    ("dissolved_pct", "nan"), ("dissolved_pct", "private-marker"),
])
def test_reject(rows, field, value):
    rows[2][field] = value
    with pytest.raises(ValueError, match=f"row 3 {field}") as error:
        analyze(rows)
    assert "private-marker" not in str(error.value)


def test_offline_paste():
    data = parse_tsv("시간\tA\tB\tstage\r\n0\t1\t0%\tacid\r\n120\t99\t50%\tbuffer",
                     time_unit="min")
    assert analyze(data["A"])["metrics"]["t50_h"] == 1
    assert analyze(data["B"])["metrics"]["t50_h"] == 2
    assert data["B"][-1]["stage"] == "buffer"
    assert parse_tsv("time_h\tA\n0\t1", time_unit="h")["A"][0]["stage"] == "single"


@pytest.mark.parametrize("text", ["time_min\tA\n0\t1", "t\tA\tA", "t\tA\n0\t", "t\tA\n0"])
def test_bad_paste(text):
    with pytest.raises(ValueError):
        parse_tsv(text, time_unit="h")


@pytest.mark.parametrize("label,unit", [
    ("시간(분)", "h"), ("Time (h)", "min"), ("TIME_MIN", "h"),
    ("경과시간 [시간]", "min"), ("Time (sec)", "h"), ("초", "min"), ("Time (days)", "h"),
])
def test_units_rejected_before_paste(label, unit):
    with pytest.raises(ValueError, match="row 1 time_unit"):
        parse_tsv(f"{label}\tA\n60\t1", time_unit=unit)


@pytest.mark.parametrize("label", ["시간", "분", "Time [min]", "시간 (분)", "time_min"])
def test_minute_headers(label):
    result = parse_tsv(f"{label}\tA\n60\t1", time_unit="min")
    assert result["A"][0]["time_h"] == 1


def test_first_data_row_and_reserved_header():
    with pytest.raises(ValueError, match="row 1 dissolved_pct INVALID_NUMBER"):
        parse_tsv("time\tA\n0\tbad", time_unit="h")
    with pytest.raises(ValueError, match="INVALID_HEADER"):
        parse_tsv("time\tstage\tA\n0\t1\t2", time_unit="h")
