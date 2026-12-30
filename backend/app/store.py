"""Case files, evidence, the audit trail and transactions, kept in SQLite.

Single reads and writes are methods on CaseStore. When a check and the change
that depends on it must not be separated, use `with store.unit() as unit:`.
Everything in the block is committed together, or not at all if it raises.
"""

from __future__ import annotations

import json
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

from sqlalchemy import func, literal_column, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .db import AutopilotSwitchRow, AuditRow, ExhibitCounterRow, ExhibitRow, IncidentLinkRow, IncidentRow, LabAnswerRow, TransactionRow, open_database
from .schemas import Incident, SimilarIncidentRef, Transaction, TransactionKind, TransactionStatus

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "exhibit.db"


class StoreUnavailable(Exception):
    """The case database cannot be read."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _incident(session: Session, incident_id: str) -> Optional[Incident]:
    data = session.scalar(select(IncidentRow.data).where(IncidentRow.id == incident_id))
    return Incident.model_validate_json(data) if data else None


def _transaction(row: TransactionRow) -> Transaction:
    return Transaction.model_validate(row, from_attributes=True)


class Unit:
    """Reads and writes that hold the write lock and are committed together. Keep slow work outside it."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_incident(self, incident_id: str) -> Optional[Incident]:
        return _incident(self._session, incident_id)

    def add_incident(self, incident: Incident) -> None:
        self._session.add(IncidentRow(id=incident.id, created_at=_now(), data=incident.model_dump_json(context={"private": True})))

    def save_incident(self, incident: Incident) -> None:
        self._session.execute(update(IncidentRow).where(IncidentRow.id == incident.id).values(data=incident.model_dump_json(context={"private": True})))

    def audit(self, incident_id: str, event_type: str, payload: Dict[str, Any]) -> None:
        self._session.add(AuditRow(incident_id=incident_id, event_type=event_type, payload=json.dumps(payload), created_at=_now()))

    def decide_link(self, incident_id: str, other_id: str, state: str, actor: str, reason: str) -> None:
        """Replace the decision about this pair. Both audit trails keep every earlier one."""
        first, second = sorted((incident_id, other_id))
        self._session.merge(IncidentLinkRow(first=first, second=second, state=state, actor=actor, reason=reason, decided_at=_now()))
        for case, other in ((incident_id, other_id), (other_id, incident_id)):
            self.audit(case, "incident_link_decided", {"actor": actor, "other": other, "state": state, "reason": reason})

    def running_transactions(self, incident_id: Optional[str] = None) -> List[Transaction]:
        query = select(TransactionRow).where(TransactionRow.status == "running").order_by(TransactionRow.id)
        if incident_id is not None:
            query = query.where(TransactionRow.incident_id == incident_id)
        return [_transaction(row) for row in self._session.scalars(query)]

    def start_transaction(
        self, incident_id: str, action_id: str, kind: TransactionKind, actor: str, command: Optional[str]
    ) -> Transaction:
        row = TransactionRow(
            incident_id=incident_id,
            action_id=action_id,
            kind=kind,
            status="running",
            actor=actor,
            command=command,
            started_at=_now(),
        )
        self._session.add(row)
        self._session.flush()  # assigns the ID, and fails here if a step is already running
        return _transaction(row)

    def record_transaction(
        self, incident_id: str, action_id: str, kind: TransactionKind, status: TransactionStatus, started_at: str, detail: str,
        actor: str, command: Optional[str],
    ) -> Transaction:
        """Add a step that is already over. It never holds up the incident's other steps."""
        row = TransactionRow(
            incident_id=incident_id, action_id=action_id, kind=kind, status=status, actor=actor, command=command,
            started_at=started_at, finished_at=_now(), detail=detail,
        )
        self._session.add(row)
        self._session.flush()  # assigns the ID
        return _transaction(row)

    def finish_transaction(self, transaction_id: int, status: TransactionStatus, detail: Optional[str]) -> None:
        """Record the outcome once. A finished transaction never changes."""
        done = self._session.execute(
            update(TransactionRow)
            .where(TransactionRow.id == transaction_id, TransactionRow.status == "running")
            .values(status=status, detail=detail, finished_at=_now())
        )
        if done.rowcount != 1:
            raise RuntimeError(f"Transaction {transaction_id} is not running")


class CaseStore:
    """SQLite-backed store for incident case files, exhibits, audit logs and transactions."""

    def __init__(self, db_path: Optional[str] = None) -> None:
        self.db_path = str(db_path or os.getenv("EXHIBIT_DB_PATH") or DEFAULT_DB_PATH)
        self.engine = open_database(self.db_path)
        self._writer = self.engine.execution_options(writes=True)

    @contextmanager
    def _read(self) -> Iterator[Session]:
        with Session(self.engine) as session:
            yield session

    @contextmanager
    def _write(self) -> Iterator[Session]:
        with Session(self._writer) as session, session.begin():
            yield session

    @contextmanager
    def unit(self) -> Iterator[Unit]:
        with self._write() as session:
            yield Unit(session)

    def check(self) -> None:
        """Raise StoreUnavailable unless the case tables can be read."""
        try:
            with self._read() as session:
                session.execute(select(IncidentRow.id).limit(1)).first()
        except SQLAlchemyError as exc:
            reason = getattr(exc, "orig", None) or type(exc).__name__
            raise StoreUnavailable(f"The case database is not available: {reason}") from exc

    # -- case files ---------------------------------------------------------

    def create_incident(self, incident: Incident) -> Incident:
        with self.unit() as unit:
            unit.add_incident(incident)
        return incident

    def get_incident(self, incident_id: str) -> Optional[Incident]:
        with self._read() as session:
            return _incident(session, incident_id)

    def update_incident(self, incident: Incident) -> Incident:
        with self.unit() as unit:
            unit.save_incident(incident)
        return incident

    def list_incidents(self) -> List[Incident]:
        newest_first = (IncidentRow.created_at.desc(), literal_column("rowid").desc())
        with self._read() as session:
            rows = session.scalars(select(IncidentRow.data).order_by(*newest_first)).all()
        return [Incident.model_validate_json(data) for data in rows]

    def watched_incidents(self) -> List[str]:
        """The incidents whose service is being watched after a fix."""
        status = func.json_extract(IncidentRow.data, "$.proposed_action.recovery_watch.status")
        with self._read() as session:
            return list(session.scalars(select(IncidentRow.id).where(status == "watching")))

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

    def link_decisions(self, incident_id: str) -> Dict[str, Dict[str, str]]:
        """What reviewers decided about this incident and others, by the other's ID."""
        here = (IncidentLinkRow.first == incident_id) | (IncidentLinkRow.second == incident_id)
        with self._read() as session:
            rows = session.scalars(select(IncidentLinkRow).where(here)).all()
            return {r.second if r.first == incident_id else r.first: {"state": r.state, "actor": r.actor, "reason": r.reason} for r in rows}

    # -- automatic fixes --------------------------------------------------------

    def autopilot_switch(self) -> Optional[Dict[str, Any]]:
        with self._read() as session:
            row = session.scalar(select(AutopilotSwitchRow).order_by(AutopilotSwitchRow.id.desc()).limit(1))
            return dict(running=row.running, changed_by=row.changed_by, changed_at=row.changed_at, reason=row.reason) if row else None

    def switch_autopilot(self, running: bool, actor: str, reason: str) -> None:
        with self._write() as session:
            session.add(AutopilotSwitchRow(running=running, changed_by=actor, changed_at=_now(), reason=reason))

    def new_incidents(self) -> List[str]:
        """IDs of incidents from monitoring that nobody has started on, oldest first. A person's own reports are left out."""
        field = lambda name: func.json_extract(IncidentRow.data, "$." + name)  # noqa: E731
        query = select(IncidentRow.id).where(
            field("status") == "new", field("alert_fingerprint").is_not(None), field("submitted_by").is_(None)
        ).order_by(IncidentRow.created_at)
        with self._read() as session:
            return list(session.scalars(query))

    def automated_incidents(self, status: str) -> List[Incident]:
        query = select(IncidentRow.data).where(func.json_extract(IncidentRow.data, "$.automation.status") == status)
        with self._read() as session:
            return [Incident.model_validate_json(data) for data in session.scalars(query)]

    # -- Fault Lab ------------------------------------------------------------

    def save_lab_answer(self, incident_id: str, truth: Dict[str, str]) -> None:
        # Isolated from case exports, tool logs, reviewer history and model input.
        with self._write() as session:
            session.add(LabAnswerRow(incident_id=incident_id, truth=json.dumps(truth)))

    def lab_answer(self, incident_id: str) -> Optional[Dict[str, str]]:
        with self._read() as session:
            truth = session.scalar(select(LabAnswerRow.truth).where(LabAnswerRow.incident_id == incident_id))
        return json.loads(truth) if truth else None

    def is_blind(self, incident_id: str) -> bool:
        """Whether nobody may be told what this exercise is. One that was picked by name is no secret."""
        truth = self.lab_answer(incident_id)
        return bool(truth) and not truth.get("picked")

    # -- evidence -------------------------------------------------------------

    def next_exhibit_id(self, prefix: str) -> str:
        """The next unused ID such as MET-17. Numbers run across all incidents, so an ID names one exhibit only."""
        with self._write() as session:
            counter = session.get(ExhibitCounterRow, prefix)
            if counter is None:
                taken = session.scalars(select(ExhibitRow.id).where(ExhibitRow.id.like(f"{prefix}-%")))
                numbers = [i.rsplit("-", 1)[1] for i in taken]
                counter = ExhibitCounterRow(prefix=prefix, last=max((int(n) for n in numbers if n.isdigit()), default=0))
                session.add(counter)
            counter.last += 1
            return f"{prefix}-{counter.last}"

    def save_exhibit(self, exhibit_id: str, incident_id: str, data: Dict[str, Any]) -> None:
        with self._write() as session:
            # Exhibits are evidence: written once, never replaced.
            session.add(ExhibitRow(id=exhibit_id, incident_id=incident_id, created_at=_now(), data=json.dumps(data)))

    def get_exhibit(self, exhibit_id: str) -> Optional[Dict[str, Any]]:
        with self._read() as session:
            data = session.scalar(select(ExhibitRow.data).where(ExhibitRow.id == exhibit_id))
        return json.loads(data) if data else None

    # -- audit trail and transactions -------------------------------------------

    def append_audit(self, incident_id: str, event_type: str, payload: Dict[str, Any]) -> None:
        with self.unit() as unit:
            unit.audit(incident_id, event_type, payload)

    def list_audit(self, incident_id: str) -> List[Dict[str, Any]]:
        """Return a case's append-only audit trail in chronological order."""
        with self._read() as session:
            rows = session.scalars(select(AuditRow).where(AuditRow.incident_id == incident_id).order_by(AuditRow.id)).all()
        return [{"id": r.id, "event": r.event_type, "payload": json.loads(r.payload), "timestamp": r.created_at} for r in rows]

    def get_transaction(self, transaction_id: int) -> Optional[Transaction]:
        with self._read() as session:
            row = session.get(TransactionRow, transaction_id)
        return _transaction(row) if row else None

    def list_transactions(
        self,
        incident_id: Optional[str] = None,
        status: Optional[TransactionStatus] = None,
        kind: Optional[TransactionKind] = None,
        limit: Optional[int] = None,
        offset: int = 0,
    ) -> Tuple[List[Transaction], int]:
        """Newest first, with the number of matches before paging."""
        filters = {TransactionRow.incident_id: incident_id, TransactionRow.status: status, TransactionRow.kind: kind}
        where = [column == value for column, value in filters.items() if value is not None]
        with self._read() as session:
            total = session.scalar(select(func.count()).select_from(TransactionRow).where(*where)) or 0
            rows = session.scalars(select(TransactionRow).where(*where).order_by(TransactionRow.id.desc()).limit(limit).offset(offset)).all()
        return [_transaction(row) for row in rows], total
