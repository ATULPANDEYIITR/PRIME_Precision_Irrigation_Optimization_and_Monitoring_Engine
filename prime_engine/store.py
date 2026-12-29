"""SQLite-backed, versioned storage for irrigation planning runs."""
from __future__ import annotations
from collections.abc import Mapping
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
from threading import RLock
from typing import Any
from uuid import uuid4

SCHEMA_VERSION = 1
RUN_TYPES = frozenset({"recommendation", "plan", "forecast"})


class StoreError(RuntimeError):
    """Raised when the run-history database cannot be used safely."""


class RunStore:
    """Thread-safe SQLite repository with explicit schema-version checks."""

    def __init__(self, database_path: str | Path) -> None:
        raw_path = str(database_path).strip()
        if not raw_path:
            raise ValueError("Database path cannot be empty.")
        if raw_path == ":memory:":
            self.database_path = raw_path
        else:
            path = Path(raw_path).expanduser()
            try:
                path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                if os.name == "posix":
                    if path.is_symlink():
                        raise StoreError("The database path must not be a symbolic link.")
                    try:
                        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                    except FileExistsError:
                        path.chmod(0o600)
                    else:
                        os.close(descriptor)
            except OSError as exc:
                raise StoreError("Unable to prepare a private PRIME database file.") from exc
            self.database_path = str(path)
        self._lock = RLock()
        self._connection: sqlite3.Connection | None = None
        try:
            self._connection = sqlite3.connect(self.database_path, timeout=5.0, check_same_thread=False)
            self._connection.row_factory = sqlite3.Row
            self._connection.execute("PRAGMA foreign_keys = ON")
            self._connection.execute("PRAGMA busy_timeout = 5000")
            if self.database_path != ":memory:":
                self._connection.execute("PRAGMA journal_mode = WAL")
            self._migrate()
        except (OSError, sqlite3.Error, StoreError) as exc:
            if self._connection is not None:
                self._connection.close()
                self._connection = None
            raise StoreError("Unable to initialize the PRIME run-history database.") from exc

    @classmethod
    def from_environment(cls) -> "RunStore":
        return cls(os.environ.get("PRIME_DATABASE_PATH", ".data/prime.sqlite3"))

    def _connection_or_raise(self) -> sqlite3.Connection:
        if self._connection is None:
            raise StoreError("The PRIME run-history database is closed.")
        return self._connection

    def _migrate(self) -> None:
        connection = self._connection_or_raise()
        with self._lock:
            version = int(connection.execute("PRAGMA user_version").fetchone()[0])
            if version > SCHEMA_VERSION:
                raise StoreError(
                    f"Database schema version {version} is newer than supported version {SCHEMA_VERSION}."
                )
            if version == 0:
                with connection:
                    connection.execute(
                        """
                        CREATE TABLE irrigation_runs (
                            id TEXT PRIMARY KEY NOT NULL,
                            run_type TEXT NOT NULL
                              CHECK (run_type IN ('recommendation', 'plan', 'forecast')),
                            created_at TEXT NOT NULL,
                            request_json TEXT NOT NULL,
                            result_json TEXT NOT NULL
                        )
                        """
                    )
                    connection.execute(
                        "CREATE INDEX idx_irrigation_runs_created_at "
                        "ON irrigation_runs(created_at DESC, id DESC)"
                    )
                    connection.execute(
                        "CREATE INDEX idx_irrigation_runs_type_created_at "
                        "ON irrigation_runs(run_type, created_at DESC, id DESC)"
                    )
                    connection.execute("PRAGMA user_version = 1")

    def save_run(self, run_type: str, request_payload: Mapping[str, Any],
                 result_payload: Mapping[str, Any]) -> dict[str, str]:
        if run_type not in RUN_TYPES:
            raise ValueError("Run type must be recommendation, plan or forecast.")
        if not isinstance(request_payload, Mapping) or not isinstance(result_payload, Mapping):
            raise ValueError("Run request and result must be JSON objects.")
        try:
            request_json = json.dumps(request_payload, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
            result_json = json.dumps(result_payload, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("Run request and result must contain valid finite JSON values.") from exc
        record_id = uuid4().hex
        created_at = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        connection = self._connection_or_raise()
        try:
            with self._lock, connection:
                connection.execute(
                    "INSERT INTO irrigation_runs (id, run_type, created_at, request_json, result_json) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (record_id, run_type, created_at, request_json, result_json),
                )
        except sqlite3.Error as exc:
            raise StoreError("Unable to save the irrigation run.") from exc
        return {"id": record_id, "run_type": run_type, "created_at": created_at}

    @staticmethod
    def _summary(row: sqlite3.Row) -> dict[str, Any]:
        result = json.loads(row["result_json"])
        run_type = row["run_type"]
        if run_type == "recommendation":
            status, volume = result.get("status_label", result.get("status")), result.get("gross_volume_m3")
        elif run_type == "plan":
            status, volume = result.get("plan_status"), result.get("scheduled_volume_m3")
        else:
            status, volume = result.get("forecast_status"), result.get("recommended_gross_volume_m3")
        return {"id": row["id"], "run_type": run_type, "created_at": row["created_at"],
                "status": status, "volume_m3": volume}

    def list_runs(self, run_type: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
        if run_type is not None and run_type not in RUN_TYPES:
            raise ValueError("run_type must be recommendation, plan or forecast.")
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 100:
            raise ValueError("limit must be an integer between 1 and 100.")
        connection = self._connection_or_raise()
        try:
            with self._lock:
                if run_type is None:
                    rows = connection.execute(
                        "SELECT id, run_type, created_at, result_json FROM irrigation_runs "
                        "ORDER BY created_at DESC, id DESC LIMIT ?", (limit,)
                    ).fetchall()
                else:
                    rows = connection.execute(
                        "SELECT id, run_type, created_at, result_json FROM irrigation_runs "
                        "WHERE run_type = ? ORDER BY created_at DESC, id DESC LIMIT ?",
                        (run_type, limit),
                    ).fetchall()
        except sqlite3.Error as exc:
            raise StoreError("Unable to read irrigation run history.") from exc
        return [self._summary(row) for row in rows]

    def get_run(self, record_id: str) -> dict[str, Any] | None:
        if not isinstance(record_id, str) or len(record_id) != 32:
            return None
        connection = self._connection_or_raise()
        try:
            with self._lock:
                row = connection.execute(
                    "SELECT id, run_type, created_at, request_json, result_json "
                    "FROM irrigation_runs WHERE id = ?", (record_id,)
                ).fetchone()
        except sqlite3.Error as exc:
            raise StoreError("Unable to read the requested irrigation run.") from exc
        if row is None:
            return None
        return {"id": row["id"], "run_type": row["run_type"], "created_at": row["created_at"],
                "request": json.loads(row["request_json"]), "result": json.loads(row["result_json"])}

    def ping(self) -> bool:
        try:
            with self._lock:
                self._connection_or_raise().execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error as exc:
            raise StoreError("The PRIME run-history database is unavailable.") from exc

    def close(self) -> None:
        with self._lock:
            if self._connection is not None:
                self._connection.close()
                self._connection = None
