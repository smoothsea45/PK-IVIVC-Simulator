"""Check metadata joins, not source-study accuracy."""
import csv
from pathlib import Path


def table(name, key):
    with (Path(__file__).resolve().parents[2] / "registers" / name).open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert rows and all(None not in r and None not in r.values() for r in rows)
    indexed = {r[key]: r for r in rows}
    assert "" not in indexed and len(indexed) == len(rows)
    return indexed


def test_registry_links():
    sources = table("sources.csv", "source_id")
    curves = table("profiles.csv", "profile_id")
    for curve in curves.values():
        assert curve["source_id"] in sources
        if curve["kind"] == "dissolution":
            assert not curve["dose_mg"] and not curve["dose_basis"]
    for link in table("links.csv", "pair_id").values():
        assert link["evidence_source_id"] in sources
        pk = curves[link["pk_profile_id"]]
        dis = curves[link["dissolution_profile_id"]]
        assert (pk["kind"], dis["kind"]) == ("pk", "dissolution")
        for field in ("study_id", "formulation_id"):
            assert pk[field] and pk[field] == dis[field]
        if link["analysis_role"] in {"train", "validation"}:
            assert link["review_status"] == "reviewed"
            assert link["match_level"] == "same_batch"
            assert link["evidence_location"]
