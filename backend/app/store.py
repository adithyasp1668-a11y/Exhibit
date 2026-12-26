from __future__ import annotations

import json
import os
import sqlite3
from contextlib import closing, contextmanager
from typing import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .schemas import Incident, SimilarIncidentRef

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "exhibit.db"


class StoreUnavailable(Exception):
    """The case database cannot be read."""


class CaseStore:
    """SQLite-backed store for incident case files, exhibits, and audit logs."""

    def __init__(self, db_path: Optional[str] = None) -> None:
        self.db_path = str(db_path or os.getenv("EXHIBIT_DB_PATH") or DEFAULT_DB_PATH)
        self._init_db()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        # SQLite's transaction context commits or rolls back but leaves the handle open.
        with closing(sqlite3.connect(self.db_path, check_same_thread=False)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL;")
            with conn:
                yield conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS incidents (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    data TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS lab_answers (
                    incident_id TEXT PRIMARY KEY,
                    truth TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS exhibits (
                    id TEXT PRIMARY KEY,
                    incident_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    data TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    incident_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS exhibit_counters (
                    prefix TEXT PRIMARY KEY,
                    last INTEGER NOT NULL
                );
                """
            )

    def check(self) -> None:
        """Raise StoreUnavailable unless the case tables can be read."""
        try:
            with self._connect() as conn:
                conn.execute("SELECT id FROM incidents LIMIT 1").fetchone()
        except sqlite3.Error as exc:
            raise StoreUnavailable(f"The case database is not available: {exc}") from exc

    def create_incident(self, incident: Incident) -> Incident:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO incidents (id, created_at, data) VALUES (?, ?, ?)",
                (incident.id, now, incident.model_dump_json()),
            )
        return incident

    def list_incidents(self) -> List[Incident]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT data FROM incidents ORDER BY created_at DESC"
            ).fetchall()
        return [Incident.model_validate_json(r["data"]) for r in rows]

    def find_by_fingerprint(self, fingerprint: str) -> Optional[Incident]:
        return next((i for i in self.list_incidents() if i.alert_fingerprint == fingerprint), None)

    def find_similar_incidents(
        self, service: str, metric: str, exclude_id: str, limit: int = 3
    ) -> List[SimilarIncidentRef]:
        """Past human-confirmed incidents on the same service or metric, with the cause the reviewer settled on."""
        matches: List[SimilarIncidentRef] = []
        for inc in self.list_incidents():
            if inc.id == exclude_id or inc.status != "confirmed" or not inc.causes:
                continue
            cause = inc.corrected_cause or inc.causes[0]
            if inc.service == service or cause.service == service or inc.metric == metric:
                confirmed_at = inc.reviews[0].timestamp if inc.reviews else inc.firing_time
                matches.append(
                    SimilarIncidentRef(
                        id=inc.id,
                        service=cause.service,
                        cause_type=cause.cause_type,
                        summary=cause.summary,
                        confirmed_at=confirmed_at,
                    )
                )
            if len(matches) >= limit:
                break
        return matches

    def get_incident(self, incident_id: str) -> Optional[Incident]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT data FROM incidents WHERE id = ?", (incident_id,)
            ).fetchone()
        if not row:
            return None
        return Incident.model_validate_json(row["data"])

    @contextmanager
    def investigation_start(self, incident_id: str) -> Iterator[Optional[Incident]]:
        """Serialize eligibility, state reset and audit across SQLite connections."""
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT data FROM incidents WHERE id = ?", (incident_id,)).fetchone()
            incident = Incident.model_validate_json(row["data"]) if row else None
            yield incident
            if incident is not None:
                conn.execute("UPDATE incidents SET data = ? WHERE id = ?", (incident.model_dump_json(), incident_id))
                conn.execute(
                    "INSERT INTO audit_log (incident_id, event_type, payload, created_at) VALUES (?, ?, ?, ?)",
                    (incident_id, "investigation_started", "{}", datetime.now(timezone.utc).isoformat()),
                )

    def save_recovery(self, incident, actor, check):
        action = incident.proposed_action
        payload = {"action_id": action.id, "actor": actor, "observation": check.model_dump()}
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT data FROM incidents WHERE id = ?", (incident.id,)).fetchone()
            if not row:
                return False
            current = Incident.model_validate_json(row["data"])
            if current.proposed_action != action or current.status == "investigating":
                return False
            current.proposed_action.recovery = check
            conn.execute("UPDATE incidents SET data = ? WHERE id = ?", (current.model_dump_json(), current.id))
            conn.execute("INSERT INTO audit_log (incident_id,event_type,payload,created_at) VALUES (?,?,?,?)",
                         (current.id, "recovery_checked", json.dumps(payload), datetime.now(timezone.utc).isoformat()))
        return True

    def update_incident(self, incident: Incident) -> Incident:
        with self._connect() as conn:
            conn.execute(
                "UPDATE incidents SET data = ? WHERE id = ?",
                (incident.model_dump_json(), incident.id),
            )
        return incident

    def save_lab_answer(self, incident_id: str, truth: Dict[str, str]) -> None:
        # Isolated from case exports, tool logs, reviewer history and model input.
        with self._connect() as conn:
            conn.execute("INSERT INTO lab_answers VALUES (?, ?)", (incident_id, json.dumps(truth)))

    def lab_answer(self, incident_id: str) -> Optional[Dict[str, str]]:
        with self._connect() as conn:
            row = conn.execute("SELECT truth FROM lab_answers WHERE incident_id=?", (incident_id,)).fetchone()
        return json.loads(row["truth"]) if row else None

    def next_exhibit_id(self, prefix: str) -> str:
        """The next unused ID such as MET-17. Numbers run across all incidents, so an ID names one exhibit only."""
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT last FROM exhibit_counters WHERE prefix = ?", (prefix,)).fetchone()
            if row is None:
                taken = [r["id"] for r in conn.execute("SELECT id FROM exhibits WHERE id LIKE ?", (f"{prefix}-%",))]
                last = max((int(i.rsplit("-", 1)[1]) for i in taken if i.rsplit("-", 1)[1].isdigit()), default=0)
            else:
                last = row["last"]
            conn.execute(
                "INSERT INTO exhibit_counters (prefix, last) VALUES (?, ?) ON CONFLICT(prefix) DO UPDATE SET last = excluded.last",
                (prefix, last + 1),
            )
        return f"{prefix}-{last + 1}"

    def save_exhibit(self, exhibit_id: str, incident_id: str, data: Dict[str, Any]) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            # Exhibits are evidence: written once, never replaced.
            conn.execute(
                "INSERT INTO exhibits (id, incident_id, created_at, data) VALUES (?, ?, ?, ?)",
                (exhibit_id, incident_id, now, json.dumps(data)),
            )

    def get_exhibit(self, exhibit_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT data FROM exhibits WHERE id = ?", (exhibit_id,)
            ).fetchone()
        if not row:
            return None
        return json.loads(row["data"])

    def append_audit(self, incident_id: str, event_type: str, payload: Dict[str, Any]) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO audit_log (incident_id, event_type, payload, created_at) VALUES (?, ?, ?, ?)",
                (incident_id, event_type, json.dumps(payload), now),
            )

    def list_audit(self, incident_id: str) -> List[Dict[str, Any]]:
        """Return a case's append-only audit trail in chronological order."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, event_type, payload, created_at FROM audit_log "
                "WHERE incident_id = ? ORDER BY id ASC",
                (incident_id,),
            ).fetchall()
        return [
            {
                "id": row["id"],
                "event": row["event_type"],
                "payload": json.loads(row["payload"]),
                "timestamp": row["created_at"],
            }
            for row in rows
        ]
