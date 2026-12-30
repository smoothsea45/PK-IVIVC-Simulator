"""Local storage boundary. Trusted deployment must verify isolation and paths.

No implicit persistence, network operations, logging or remote fallback.
This module is not a deployment/isolation checker. Without a trusted
authorization adapter, disk access is denied. Keep it out of public builds.
"""
from collections.abc import Callable, Iterable, Mapping
from contextlib import contextmanager
import json
import os
from pathlib import Path
import sqlite3
import stat

from .schema import LITERATURE, WORKSPACE, SCHEMA_VERSION

Authorizer = Callable[[Path], bool]
_IDS = {"literature": 0x504B4C49, "workspace": 0x504B5753}
_NAMES = {"literature": "literature.db", "workspace": "workspace.db"}


class StorageError(ValueError):
    """Fixed code only; never include a file name, data or SQLite message."""


def _require(condition: bool, code: str) -> None:
    if not condition:
        raise StorageError(code)


def _json(value: object) -> str:
    try:
        return json.dumps(value, allow_nan=False, ensure_ascii=False, sort_keys=True)
    except (TypeError, ValueError, OverflowError):
        pass
    raise StorageError("INVALID_PAYLOAD")


def _identity(value: object) -> str:
    _require(isinstance(value, str) and bool(value.strip()), "INVALID_ID")
    return value


class LocalStorage:
    """Explicit local I/O; construction does not touch disk.

    authorize must be supplied by a trusted, independently verified deployment
    adapter. It must check OS isolation, local non-sync location, access rights
    and backup policy every time. A user checkbox or path prefix is insufficient.
    Tests inject a synthetic-only adapter.
    """

    def __init__(self, root: Path, authorize: Authorizer | None = None):
        self.root = Path(root)
        self.authorize = authorize

    def _path(self, name: str) -> Path:
        path = self.root / name
        try:
            _require(self.root.is_absolute() and ".." not in self.root.parts,
                     "PATH_DENIED")
            _require(self.authorize is not None and self.authorize(path) is True,
                     "PATH_DENIED")
            _require(self.root.is_dir(), "PATH_DENIED")
            for p in (path, *path.parents):
                _require(not p.is_symlink(), "PATH_DENIED")
                if p.exists():
                    st = p.lstat()
                    _require(not getattr(st, "st_file_attributes", 0) &
                             getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 1024),
                             "PATH_DENIED")
                    if p == path:
                        _require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1, "PATH_DENIED")
                if p != path:
                    _require(not (p / ".git").exists(), "PATH_DENIED")
                    _require(not any(token in p.name.casefold()
                                     for token in ("onedrive", "dropbox", "icloud",
                                                   "google drive", "googledrive")),
                             "PATH_DENIED")
            for suffix in ("-wal", "-shm", "-journal"):
                side = Path(str(path) + suffix)
                _require(self.authorize(side) is True, "PATH_DENIED")
                _require(not side.is_symlink(), "PATH_DENIED")
                if side.exists():
                    st = side.lstat()
                    _require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and
                             not getattr(st, "st_file_attributes", 0) &
                             getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 1024),
                             "PATH_DENIED")
            return path
        except StorageError:
            raise
        except Exception:
            pass
        raise StorageError("PATH_DENIED")

    @contextmanager
    def _connect(self, path: Path, kind: str, *, write: bool = False, new: bool = False):
        connection = None
        try:
            uri = path.as_uri() + ("?mode=rw" if write else "?mode=ro")
            connection = sqlite3.connect(uri, uri=True, isolation_level=None)
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA temp_store=MEMORY")
            connection.execute("PRAGMA trusted_schema=OFF")
            if not new:
                _require(connection.execute("PRAGMA application_id").fetchone()[0]
                         == _IDS[kind], "WRONG_DATABASE")
                _require(connection.execute("PRAGMA user_version").fetchone()[0]
                         == SCHEMA_VERSION, "UNSUPPORTED_SCHEMA")
            if write:
                _require(connection.execute("PRAGMA journal_mode=DELETE").fetchone()[0]
                         == "delete", "JOURNAL_MODE")
                connection.execute("PRAGMA synchronous=FULL")
            else:
                connection.execute("PRAGMA query_only=ON")
            yield connection
            return
        except StorageError:
            raise
        except (sqlite3.Error, OSError, ValueError, TypeError):
            pass
        finally:
            if connection is not None:
                connection.close()
        raise StorageError("DATABASE_OPERATION_FAILED")

    @contextmanager
    def _new_file(self, path: Path):
        created = False
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            created = True
            os.close(fd)
            yield
        except Exception as exc:
            if created:
                try:
                    path.unlink()
                except OSError:
                    raise StorageError("CLEANUP_FAILED") from None
            if isinstance(exc, StorageError):
                raise
            raise StorageError("DATABASE_OPERATION_FAILED") from None

    @staticmethod
    def _check(c: sqlite3.Connection) -> None:
        _require(c.execute("PRAGMA integrity_check").fetchall() == [("ok",)],
                 "INTEGRITY_FAILED")
        _require(not c.execute("PRAGMA foreign_key_check").fetchall(), "INTEGRITY_FAILED")

    @staticmethod
    def _initialize(c: sqlite3.Connection, kind: str) -> None:
        # Scripts and their identifiers are constants, never user input.
        c.executescript("BEGIN IMMEDIATE; " +
                        (LITERATURE if kind == "literature" else WORKSPACE))
        c.execute(f"PRAGMA application_id={_IDS[kind]}")
        c.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
        c.execute("COMMIT")

    def create_literature(self, version: str, *, records: Mapping | None = None,
                          approved: bool = False) -> None:
        """Provision empty versioned catalogue; separate from analysis access."""
        _require(approved is True, "APPROVAL_REQUIRED")
        _identity(version)
        path = self._path(_NAMES["literature"])
        with self._new_file(path), self._connect(path, "literature", write=True, new=True) as c:
            self._initialize(c, "literature")
            c.execute("BEGIN IMMEDIATE")
            c.execute("INSERT INTO library_info VALUES (?)", (version,))
            self._populate(c, records or {})
            self._check(c)
            c.execute("COMMIT")

    @staticmethod
    def _populate(c: sqlite3.Connection, records: Mapping) -> None:
        """Load an explicit normalized catalogue into a new immutable publication.

        The caller supplies provenance and approved records; no online lookup.
        Column order follows the schema, and only fixed table names are accepted.
        """
        tables = ("publications", "sources", "studies", "study_publications",
                  "formulations", "batches", "profiles", "profile_sources",
                  "observations", "profile_links", "link_sources")
        _require(isinstance(records, Mapping) and not (set(records) - set(tables)),
                 "INVALID_CATALOGUE")
        for table in tables:
            columns = [r[1] for r in c.execute(f"PRAGMA table_info({table})")]
            payload = []
            for row in records.get(table, ()):
                _require(isinstance(row, Mapping) and not (set(row) - set(columns)),
                         "INVALID_CATALOGUE")
                if table == "observations":
                    from math import isfinite
                    data = row.get("row_json")
                    _require(isinstance(data, Mapping) and
                             data.get("profile_id") == row.get("profile_id") and
                             data.get("time_h") == row.get("time_h") and
                             isinstance(data.get("time_h"), (float, int)) and
                             not isinstance(data.get("time_h"), bool) and
                             isfinite(data["time_h"]) and data["time_h"] >= 0,
                             "INVALID_OBSERVATION")
                    kind_row = c.execute("SELECT kind FROM profiles WHERE profile_id=?",
                                         (row.get("profile_id"),)).fetchone()
                    _require(kind_row is not None, "REFERENCE_MISSING")
                    if kind_row[0] == "pk":
                        status, value = data.get("status"), data.get("concentration_ng_ml")
                        _require("concentration_ng_ml" in data and status in ("observed","blq","missing"),
                                 "INVALID_OBSERVATION")
                        valid = (isinstance(value, (int,float)) and not isinstance(value,bool)
                                 and isfinite(value) and value >= 0) if status == "observed" else value in (None,"")
                    else:
                        value = data.get("dissolved_pct")
                        valid = (isinstance(value,(int,float)) and not isinstance(value,bool)
                                 and isfinite(value) and isinstance(data.get("stage"),str)
                                 and bool(data["stage"].strip()))
                    _require(valid, "INVALID_OBSERVATION")
                payload.append(tuple(_json(row[col]) if col in ("metadata","row_json") and col in row
                                     else row.get(col) for col in columns))
            marks = ",".join("?" for _ in columns)
            c.executemany(f"INSERT INTO {table} VALUES ({marks})", payload)
        _require(not c.execute("""SELECT p.profile_id FROM profiles p JOIN batches b
                 ON p.batch_id=b.batch_id WHERE p.formulation_id != b.formulation_id""").fetchall(),
                 "BATCH_FORMULATION_MISMATCH")
        _require(not c.execute("""SELECT l.pair_id FROM profile_links l
                 JOIN profiles p ON l.pk_profile_id=p.profile_id
                 JOIN profiles d ON l.dissolution_profile_id=d.profile_id
                 WHERE p.kind!='pk' OR d.kind!='dissolution'""").fetchall(),
                 "PROFILE_KIND_MISMATCH")

    def _library(self, expected_version: str):
        _identity(expected_version)
        return self._connect(self._path(_NAMES["literature"]), "literature")

    @staticmethod
    def _version(c: sqlite3.Connection, expected: str) -> None:
        _require(c.execute("SELECT version FROM library_info").fetchall() == [(expected,)],
                 "LITERATURE_VERSION_MISMATCH")

    def profile_rows(self, version: str, profile_id: str, revision: int) -> list[dict]:
        """Return v0.1 rows from the explicitly requested, immutable revision."""
        _require(isinstance(revision, int) and not isinstance(revision, bool) and revision > 0,
                 "INVALID_REVISION")
        with self._library(version) as c:
            c.execute("BEGIN")
            self._version(c, version)
            rows = c.execute(
                "SELECT row_json FROM observations WHERE profile_id=? AND revision=? ORDER BY time_h",
                (_identity(profile_id), revision)).fetchall()
            _require(bool(rows), "REFERENCE_MISSING")
            return [json.loads(row[0]) for row in rows]

    def _refs(self, refs: Iterable[Mapping]) -> list[dict]:
        snapshots = []
        for ref in refs:
            try:
                version, pid, rev = ref["version"], ref["profile_id"], ref["revision"]
            except (KeyError, TypeError):
                raise StorageError("INVALID_REFERENCE") from None
            snapshots.append(dict(version=version, profile_id=pid, revision=rev,
                                  rows=self.profile_rows(version, pid, rev)))
        return snapshots

    def save(self, project_id: str, inputs: object, results: object, *,
             references: Iterable[Mapping] = (), approved: bool = False) -> int:
        """Append an explicit revision. All inputs, references and outputs commit together."""
        _require(approved is True, "APPROVAL_REQUIRED")
        _identity(project_id)
        snapshot = _json(dict(inputs=inputs, results=results, references=self._refs(references)))
        path = self._path(_NAMES["workspace"])

        def insert(c: sqlite3.Connection) -> int:
            c.execute("BEGIN IMMEDIATE")
            revision = c.execute(
                "SELECT COALESCE(MAX(revision),0)+1 FROM project_revisions WHERE project_id=?",
                (project_id,)).fetchone()[0]
            c.execute("INSERT INTO project_revisions VALUES (?,?,?)", (project_id, revision, snapshot))
            c.execute("COMMIT")
            return revision

        if path.exists():
            with self._connect(path, "workspace", write=True) as c:
                return insert(c)
        with self._new_file(path), self._connect(path, "workspace", write=True, new=True) as c:
            self._initialize(c, "workspace")
            return insert(c)

    def load(self, project_id: str, revision: int) -> dict:
        """Reject missing/replaced references. Never substitute a current version."""
        with self._connect(self._path(_NAMES["workspace"]), "workspace") as c:
            row = c.execute("SELECT snapshot FROM project_revisions WHERE project_id=? AND revision=?",
                            (_identity(project_id), revision)).fetchone()
            _require(row is not None, "PROJECT_MISSING")
            snapshot = json.loads(row[0])
        for ref in snapshot["references"]:
            _require(self.profile_rows(ref["version"], ref["profile_id"], ref["revision"])
                     == ref["rows"], "REFERENCE_CHANGED")
        return snapshot

    def backup(self, kind: str, number: int, *, approved: bool = False) -> None:
        """Explicit consistent SQLite backup with integrity/row count checks."""
        _require(approved is True, "APPROVAL_REQUIRED")
        _require(kind in _NAMES and isinstance(number, int) and
                 not isinstance(number, bool) and number > 0, "INVALID_BACKUP")
        src = self._path(_NAMES[kind])
        dst = self._path(f"{kind}-backup-{number}.db")
        with self._connect(src, kind) as c, self._new_file(dst):
            with self._connect(dst, kind, write=True, new=True) as target:
                c.execute("BEGIN")
                tables = [r[0] for r in c.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
                # Quote identifiers even when opening a malformed local database.
                def counts(db):
                    return [db.execute('SELECT COUNT(*) FROM "' + t.replace('"','""') + '"')
                            .fetchone()[0] for t in tables]
                before = counts(c)
                c.backup(target)
                self._check(target)
                _require(counts(target) == before, "BACKUP_COUNT_MISMATCH")
                _require(target.execute("PRAGMA user_version").fetchone()[0]
                         == SCHEMA_VERSION, "UNSUPPORTED_SCHEMA")
