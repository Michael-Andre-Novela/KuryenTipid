"""Local saved households and immutable calculation records.

The API supplies validated configurations and checked planner results. This
module does not import the GA, run optimization, or write research archives.
Snapshot hashes detect damaged or changed payload bytes; they are not digital
signatures or an authentication mechanism.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator


SCHEMA_VERSION = 1


class StorageError(RuntimeError):
    """The local store could not complete an operation safely."""


class NotFoundError(StorageError):
    """A requested saved household or calculation does not exist."""


class ConflictError(StorageError):
    """The caller edited an older version of a saved household."""


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _canonical(value: dict) -> str:
    if not isinstance(value, dict):
        raise StorageError("The saved data must be a JSON object.")
    try:
        encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        encoded.encode("utf-8")
        return encoded
    except (TypeError, ValueError, OverflowError, RecursionError, UnicodeError) as exc:
        raise StorageError("The data could not be saved as valid JSON.") from exc


def _decode(value: str) -> dict:
    def reject_constant(_value):
        raise ValueError("Nonfinite JSON value")

    try:
        parsed = json.loads(value, parse_constant=reject_constant)
        if not isinstance(parsed, dict):
            raise ValueError("Object required")
        return parsed
    except (TypeError, ValueError, RecursionError) as exc:
        raise StorageError("A saved record is damaged and could not be opened.") from exc


def _page(limit: int, offset: int) -> None:
    if type(limit) is not int or not 1 <= limit <= 100:
        raise StorageError("The page size must be an integer from 1 to 100.")
    if type(offset) is not int or not 0 <= offset <= 2**63 - 1:
        raise StorageError("The page offset must be a supported nonnegative integer.")


def _name(name: str) -> str:
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
        raise StorageError("A saved household needs a name of 1 to 80 characters.")
    return name.strip()


class Store:
    """SQLite store with a short-lived connection for each operation.

    A private keeper connection keeps an optional ``:memory:`` database alive
    between operations. Each Store gets its own independent memory database.
    File-backed stores survive new Store instances and application restarts.
    """

    def __init__(self, database_path: str | Path):
        self._closed = False
        self._keeper = None
        self._uri = str(database_path) == ":memory:"
        if self._uri:
            self._database = f"file:kuryentipid-{uuid.uuid4().hex}?mode=memory&cache=shared"
        else:
            try:
                path = Path(database_path).expanduser().resolve()
                path.parent.mkdir(parents=True, exist_ok=True)
            except (OSError, TypeError, ValueError) as exc:
                raise StorageError("The local saved-work database is unavailable.") from exc
            self._database = str(path)
        try:
            if self._uri:
                self._keeper = self._connect(keeper=True)
            self._initialize()
        except sqlite3.Error as exc:
            self.close()
            raise StorageError("The local saved-work database is unavailable.") from exc
        except Exception:
            self.close()
            raise

    def _connect(self, *, keeper: bool = False) -> sqlite3.Connection:
        connection = sqlite3.connect(self._database, timeout=5, isolation_level=None,
                                     uri=self._uri, check_same_thread=not keeper)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    @contextmanager
    def _session(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        if self._closed:
            raise StorageError("The local saved-work database is closed.")
        connection = None
        try:
            connection = self._connect()
            connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            try:
                yield connection
                connection.commit()
            except BaseException:
                connection.rollback()
                raise
        except sqlite3.Error as exc:
            raise StorageError("The local saved-work database could not complete this operation.") from exc
        finally:
            if connection is not None:
                connection.close()

    def _initialize(self) -> None:
        with self._session(write=True) as connection:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, SCHEMA_VERSION):
                raise StorageError("This saved-work database version is not supported by this application.")
            if version == 0:
                existing = connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT GLOB 'sqlite_*'"
                ).fetchall()
                if existing:
                    raise StorageError("The existing database is not a recognized saved-work database.")
                connection.execute("""
                    CREATE TABLE households (
                        id TEXT PRIMARY KEY,
                        name TEXT NOT NULL,
                        configuration_json TEXT NOT NULL,
                        version INTEGER NOT NULL CHECK (version >= 1),
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    )
                """)
                connection.execute("""
                    CREATE TABLE calculations (
                        id TEXT PRIMARY KEY,
                        kind TEXT NOT NULL CHECK (kind IN ('plan', 'recalculate')),
                        created_at TEXT NOT NULL,
                        saved_household_id TEXT REFERENCES households(id),
                        household_name TEXT,
                        household_version INTEGER,
                        previous_record_id TEXT REFERENCES calculations(id),
                        result_json TEXT NOT NULL,
                        result_sha256 TEXT NOT NULL
                    )
                """)
                connection.execute("CREATE INDEX calculations_household_created ON calculations(saved_household_id, created_at DESC, id DESC)")
                connection.execute("CREATE INDEX calculations_created ON calculations(created_at DESC, id DESC)")
                connection.execute("PRAGMA user_version = 1")
            # Fail cleanly if a claimed version-1 database lacks its schema.
            connection.execute("SELECT id, name, configuration_json, version, created_at, updated_at FROM households LIMIT 0")
            connection.execute("SELECT id, kind, created_at, saved_household_id, household_name, household_version, previous_record_id, result_json, result_sha256 FROM calculations LIMIT 0")

    def close(self) -> None:
        self._closed = True
        if self._keeper is not None:
            self._keeper.close()
            self._keeper = None

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()

    @staticmethod
    def _household(row: sqlite3.Row) -> dict:
        return {
            "id": row["id"], "name": row["name"],
            "configuration": _decode(row["configuration_json"]),
            "version": row["version"], "createdAt": row["created_at"],
            "updatedAt": row["updated_at"],
        }

    @staticmethod
    def _household_row(connection, household_id: str) -> sqlite3.Row:
        row = connection.execute("SELECT * FROM households WHERE id = ?", (household_id,)).fetchone()
        if row is None:
            raise NotFoundError("The saved household does not exist.")
        return row

    def create_household(self, name: str, configuration: dict) -> dict:
        name, encoded = _name(name), _canonical(configuration)
        household_id, timestamp = uuid.uuid4().hex, _timestamp()
        with self._session(write=True) as connection:
            connection.execute(
                "INSERT INTO households(id, name, configuration_json, version, created_at, updated_at) VALUES (?, ?, ?, 1, ?, ?)",
                (household_id, name, encoded, timestamp, timestamp),
            )
            return self._household(self._household_row(connection, household_id))

    def update_household(self, household_id: str, name: str, configuration: dict, expected_version: int) -> dict:
        name, encoded = _name(name), _canonical(configuration)
        if type(expected_version) is not int or expected_version < 1:
            raise StorageError("The expected household version must be a positive integer.")
        with self._session(write=True) as connection:
            current = self._household_row(connection, household_id)
            if current["version"] != expected_version:
                raise ConflictError("This household changed after it was opened. Reopen the latest version before saving updates.")
            connection.execute(
                "UPDATE households SET name = ?, configuration_json = ?, version = version + 1, updated_at = ? WHERE id = ? AND version = ?",
                (name, encoded, _timestamp(), household_id, expected_version),
            )
            return self._household(self._household_row(connection, household_id))

    def get_household(self, household_id: str) -> dict:
        with self._session() as connection:
            return self._household(self._household_row(connection, household_id))

    def list_households(self, limit: int = 50, offset: int = 0) -> dict:
        _page(limit, offset)
        with self._session() as connection:
            total = connection.execute("SELECT COUNT(*) FROM households").fetchone()[0]
            rows = connection.execute(
                "SELECT * FROM households ORDER BY updated_at DESC, id DESC LIMIT ? OFFSET ?", (limit, offset)
            ).fetchall()
            items = []
            for row in rows:
                item = self._household(row)
                configuration = item.pop("configuration")
                try:
                    item.update(budget=configuration["budget"], rate=configuration["rate"],
                                activityCount=len(configuration["activities"]))
                except (KeyError, TypeError) as exc:
                    raise StorageError("A saved household is damaged and could not be opened.") from exc
                items.append(item)
            return {"items": items, "total": total, "limit": limit, "offset": offset}

    @staticmethod
    def _metadata(row: sqlite3.Row) -> dict:
        return {
            "id": row["id"], "kind": row["kind"], "createdAt": row["created_at"],
            "savedHouseholdId": row["saved_household_id"], "householdName": row["household_name"],
            "householdVersion": row["household_version"], "previousRecordId": row["previous_record_id"],
            "resultSha256": row["result_sha256"],
        }

    @classmethod
    def _record(cls, row: sqlite3.Row) -> dict:
        try:
            digest = hashlib.sha256(row["result_json"].encode("utf-8")).hexdigest()
        except (AttributeError, UnicodeError) as exc:
            raise StorageError("A saved calculation is damaged and could not be opened.") from exc
        if digest != row["result_sha256"]:
            raise StorageError("A saved calculation failed its integrity check and could not be opened.")
        return {"record": cls._metadata(row), "result": _decode(row["result_json"])}

    @staticmethod
    def _record_row(connection, record_id: str) -> sqlite3.Row:
        row = connection.execute("SELECT * FROM calculations WHERE id = ?", (record_id,)).fetchone()
        if row is None:
            raise NotFoundError("The saved calculation does not exist.")
        return row

    def record_calculation(self, result: dict, *, kind: str,
                           saved_household_id: str | None = None,
                           previous_record_id: str | None = None) -> dict:
        if kind not in ("plan", "recalculate"):
            raise StorageError("The calculation kind is not supported.")
        if kind == "plan" and previous_record_id is not None:
            raise StorageError("A fresh plan cannot reference a previous calculation.")
        if not isinstance(result, dict):
            raise StorageError("The saved calculation must be a JSON object.")
        # Strip a caller's record envelope without changing the original result.
        snapshot = {key: value for key, value in result.items() if key != "record"}
        if not isinstance(snapshot.get("input"), dict):
            raise StorageError("The saved calculation does not contain valid inputs.")
        encoded = _canonical(snapshot)
        digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
        record_id, timestamp = uuid.uuid4().hex, _timestamp()
        with self._session(write=True) as connection:
            household_name = snapshot.get("input", {}).get("householdName")
            household_version = None
            if saved_household_id is not None:
                household = self._household_row(connection, saved_household_id)
                household_name, household_version = household["name"], household["version"]
            if previous_record_id is not None:
                self._record(self._record_row(connection, previous_record_id))
            connection.execute("""
                INSERT INTO calculations(id, kind, created_at, saved_household_id,
                    household_name, household_version, previous_record_id, result_json, result_sha256)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (record_id, kind, timestamp, saved_household_id, household_name,
                       household_version, previous_record_id, encoded, digest))
            return self._metadata(self._record_row(connection, record_id))

    def get_record(self, record_id: str) -> dict:
        with self._session() as connection:
            return self._record(self._record_row(connection, record_id))

    def list_records(self, limit: int = 50, offset: int = 0,
                     saved_household_id: str | None = None) -> dict:
        _page(limit, offset)
        with self._session() as connection:
            where, params = "", ()
            if saved_household_id is not None:
                self._household_row(connection, saved_household_id)
                where, params = " WHERE saved_household_id = ?", (saved_household_id,)
            total = connection.execute("SELECT COUNT(*) FROM calculations" + where, params).fetchone()[0]
            rows = connection.execute(
                "SELECT * FROM calculations" + where + " ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
                (*params, limit, offset),
            ).fetchall()
            items = []
            for row in rows:
                saved = self._record(row)
                item, result = saved["record"], saved["result"]
                try:
                    plan = result["plan"]
                    item.update(status=result["status"], activityCount=len(result["profile"]["activities"]))
                    for field in ("budget", "cost", "hafi", "shortfall", "incurred", "days", "rate", "seed"):
                        item[field] = plan[field]
                except (KeyError, TypeError) as exc:
                    raise StorageError("A saved calculation is damaged and could not be listed.") from exc
                items.append(item)
            return {"items": items, "total": total, "limit": limit, "offset": offset}
