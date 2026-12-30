import sqlite3
from pathlib import Path

import pytest

from src.storage import LocalStorage, StorageError


def store(root):
    return LocalStorage(root, authorize=lambda p: p.parent == root)


def catalogue():
    return {
        "publications": [{"publication_id": "SYN-PUB", "citation": "Synthetic only"}],
        "sources": [{"source_id": "SYN-SRC", "publication_id": "SYN-PUB"}],
        "studies": [{"study_id": "SYN-ST", "metadata": {"species": "synthetic"}}],
        "study_publications": [{"study_id": "SYN-ST", "publication_id": "SYN-PUB"}],
        "formulations": [{"formulation_id": "SYN-F", "identity": "Synthetic",
                          "independence_group": "SYN-F"}],
        "profiles": [{"profile_id": "SYN-P", "study_id": "SYN-ST", "formulation_id": "SYN-F",
                      "kind": "pk", "metadata": {}}],
        "profile_sources": [{"profile_id": "SYN-P", "source_id": "SYN-SRC"}],
        "observations": [
            {"profile_id": "SYN-P", "revision": 1, "time_h": t,
             "row_json": {"profile_id": "SYN-P", "time_h": t,
                          "concentration_ng_ml": v, "status": "observed" if v is not None else "blq"},
             "original_value": str(v) if v is not None else None,
             "original_unit": "ng/mL", "source_id": "SYN-SRC", "method": "synthetic"}
            for t, v in [(0, 0), (1, 4), (3, None)]
        ],
    }


def test_no_implicit_db_or_gate(tmp_path):
    s = LocalStorage(tmp_path)
    assert not list(tmp_path.iterdir())
    with pytest.raises(StorageError, match="APPROVAL_REQUIRED"):
        s.save("P", [], {})
    with pytest.raises(StorageError, match="PATH_DENIED"):
        s.save("P", [], {}, approved=True)
    assert not list(tmp_path.iterdir())


def test_two_files_and_versioned_refs(tmp_path):
    s = store(tmp_path)
    s.create_literature("v1", records=catalogue(), approved=True)
    assert sorted(x.name for x in tmp_path.iterdir()) == ["literature.db"]
    rows = s.profile_rows("v1", "SYN-P", 1)
    assert rows[2]["status"] == "blq" and rows[2]["concentration_ng_ml"] is None
    with pytest.raises(StorageError, match="LITERATURE_VERSION_MISMATCH"):
        s.profile_rows("v2", "SYN-P", 1)
    with pytest.raises(StorageError, match="REFERENCE_MISSING"):
        s.profile_rows("v1", "SYN-P", 2)
    r = [{"version": "v1", "profile_id": "SYN-P", "revision": 1}]
    assert s.save("P", rows, {"auc": None}, references=r, approved=True) == 1
    assert s.save("P", rows, {"auc": 9}, references=r, approved=True) == 2
    assert s.load("P", 1)["results"] == {"auc": None}
    assert s.load("P", 1)["references"][0]["rows"] == rows
    with sqlite3.connect(tmp_path / "literature.db") as c:
        c.execute("UPDATE library_info SET version='v2'")
    with pytest.raises(StorageError, match="LITERATURE_VERSION_MISMATCH"):
        s.load("P", 1)


def test_failed_import_does_not_leave_file(tmp_path):
    s = store(tmp_path)
    records = catalogue()
    records["observations"][1]["row_json"]["time_h"] = 9
    with pytest.raises(StorageError, match="INVALID_OBSERVATION"):
        s.create_literature("v1", records=records, approved=True)
    assert not list(tmp_path.iterdir())


def test_rollback_and_backup(tmp_path):
    s = store(tmp_path)
    assert s.save("P", [1], {"x": 2}, approved=True) == 1
    s.backup("workspace", 1, approved=True)
    with sqlite3.connect(tmp_path / "workspace.db") as c:
        c.executescript("""CREATE TRIGGER fail_save BEFORE INSERT ON project_revisions
            BEGIN SELECT RAISE(ABORT, 'synthetic failure'); END;""")
    with pytest.raises(StorageError, match="^DATABASE_OPERATION_FAILED$"):
        s.save("P", [3], {"x": 4}, approved=True)
    assert s.load("P", 1)["results"] == {"x": 2}
    with pytest.raises(StorageError, match="PROJECT_MISSING"):
        s.load("P", 2)
    # Restore the explicitly saved backup in a separate approved test directory.
    restored = tmp_path / "restored"
    restored.mkdir()
    (restored / "workspace.db").write_bytes((tmp_path / "workspace-backup-1.db").read_bytes())
    assert store(restored).load("P", 1)["inputs"] == [1]


def test_newer_schema_refuses_write(tmp_path):
    s = store(tmp_path)
    s.save("P", [], {}, approved=True)
    with sqlite3.connect(tmp_path / "workspace.db") as c:
        c.execute("PRAGMA user_version=2")
    original = (tmp_path / "workspace.db").read_bytes()
    with pytest.raises(StorageError, match="UNSUPPORTED_SCHEMA"):
        s.save("P", [], {}, approved=True)
    assert (tmp_path / "workspace.db").read_bytes() == original


def test_unverified_sidecar_denied(tmp_path):
    s = LocalStorage(tmp_path, authorize=lambda p: p.name == "workspace.db")
    with pytest.raises(StorageError, match="PATH_DENIED"):
        s.save("P", [], {}, approved=True)
    assert not list(tmp_path.iterdir())


def test_git_path_denied(tmp_path):
    (tmp_path / ".git").mkdir()
    with pytest.raises(StorageError, match="PATH_DENIED"):
        store(tmp_path).save("P", [], {}, approved=True)


def test_symlink_denied(tmp_path):
    target = tmp_path / "target"
    target.write_text("synthetic")
    try:
        (tmp_path / "workspace.db").symlink_to(target)
    except OSError:
        pytest.skip("symlink privileges unavailable")
    with pytest.raises(StorageError, match="PATH_DENIED"):
        store(tmp_path).save("P", [], {}, approved=True)
    assert target.read_text() == "synthetic"


def test_equal_version_modified_rows_blocked(tmp_path):
    s = store(tmp_path)
    s.create_literature("v1", records=catalogue(), approved=True)
    s.save("P", [], {}, references=[{"version":"v1","profile_id":"SYN-P","revision":1}],
           approved=True)
    with sqlite3.connect(tmp_path / "literature.db") as c:
        c.execute("UPDATE observations SET row_json=? WHERE time_h=1",
                  ('{"profile_id":"SYN-P","time_h":1,"status":"observed","concentration_ng_ml":99}',))
    with pytest.raises(StorageError, match="REFERENCE_CHANGED"):
        s.load("P", 1)


def test_no_socket_calls_from_storage(tmp_path, monkeypatch):
    import socket

    def denied(*args, **kwargs):
        pytest.fail("unexpected network call")

    monkeypatch.setattr(socket, "socket", denied)
    monkeypatch.setattr(socket, "getaddrinfo", denied)
    s = store(tmp_path)
    s.create_literature("v1", records=catalogue(), approved=True)
    s.save("P", s.profile_rows("v1", "SYN-P", 1), {}, approved=True)
    s.backup("workspace", 1, approved=True)
    assert s.load("P", 1)["inputs"][0]["status"] == "observed"
