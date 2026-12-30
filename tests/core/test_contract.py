"""Shared behavior and engine-specific boundaries on synthetic inputs."""
from copy import deepcopy

import pytest

from src import core, dissolution, pk
from src.dissolution.offline_input import parse_tsv


def sample(t):
    return dict(profile_id="SYN", time_h=t, concentration_ng_ml=2,
                status="observed", dissolved_pct=2, stage="single")


@pytest.mark.parametrize("engine", [pk, dissolution])
@pytest.mark.parametrize("value,code", [
    (False, "INVALID_NUMBER"), ("private-marker", "INVALID_NUMBER"),
    (float("nan"), "NONFINITE"), ("inf", "NONFINITE"),
    (0, "INVALID_TIME"), (-1, "INVALID_TIME"),
])
def test_time_errors(engine, value, code):
    with pytest.raises(ValueError) as exc:
        engine.analyze([sample(0), sample(value)])
    assert str(exc.value) == f"row 2 time_h {code}"


@pytest.mark.parametrize("engine", [pk, dissolution])
def test_profile_contract(engine):
    with pytest.raises(ValueError, match="EMPTY_PROFILE"):
        engine.analyze(iter(()))
    with pytest.raises(ValueError, match="row 2 profile_id MIXED_PROFILES"):
        engine.analyze([sample(0), dict(sample(1), profile_id="SYN-B")])
    with pytest.raises(ValueError, match="row 1 time_h MISSING_FIELD"):
        engine.analyze([{"profile_id": "SYN"}])
    rows = [sample("0"), sample("1")]
    original = deepcopy(rows)
    assert engine.analyze(iter(rows)) == engine.analyze(rows)
    assert original == rows


def test_units():
    assert core.hours(90, 1, "min") == core.hours(1.5, 1)
    with pytest.raises(ValueError, match="time_unit UNKNOWN"):
        core.hours(90, 1, "seconds")
    with pytest.raises(ValueError, match="row 2 time_h INVALID_TIME"):
        parse_tsv("min\tA\n60\t1\n60\t2", time_unit="min")


def test_domain_rules():
    rows = [dict(sample(i), dissolved_pct=-i, concentration_ng_ml=-i) for i in range(3)]
    with pytest.raises(ValueError, match="NEGATIVE_CONCENTRATION"):
        pk.analyze(rows)
    result = dissolution.analyze(rows)
    assert result["warnings"] == ["OUT_OF_RANGE", "DECREASE"]
    assert [w["row"] for w in result["settings"]["warning_details"]] == [2, 2, 3, 3]
    assert result["settings"]["missing_reasons"]["t50_h"] == "NOT_REACHED"


def test_blq_keeps_row_positions():
    rows = [sample(0), dict(sample(1), status="blq", concentration_ng_ml=None)]
    result = pk.analyze(rows)
    assert result["settings"]["warning_details"] == [
        {"row": 2, "field": "status", "code": "BLQ"}]
    assert result["metrics"]["auc_first_last_ng_h_ml"] is None


def test_string_is_not_a_sequence_of_targets():
    with pytest.raises(ValueError, match="INVALID_TARGETS"):
        dissolution.analyze([sample(0)], "50")
