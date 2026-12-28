"""Stores V2 events and reads transactions back. Every query is scoped to one workspace."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone
from hashlib import sha256
from typing import Any, Dict, Iterable, List, Optional

from sqlalchemy import Engine, func, insert, select, tuple_, update

from .contract import Event, ServiceSnapshot, Workflow, WorkflowError
from .state import derive
from .tables import ConflictRow, EventRow, ServiceSnapshotRow, TransactionRow, V2Base, WorkflowRow


class UnknownWorkflow(ValueError):
    """The event names a workflow, version or operation that is not configured."""


class EventConflict(Exception):
    """The event contradicts evidence that is already stored."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _of(table: Any, workspace: str, workflow: str, transaction_id: str) -> Any:
    return (table.workspace == workspace) & (table.workflow == workflow) & (table.transaction_id == transaction_id)


class Ledger:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        V2Base.metadata.create_all(engine)

    def _write(self) -> Any:
        # Takes the write lock first, so a check and the insert that depends on it cannot be separated.
        return self._engine.execution_options(writes=True).begin()

    def import_workflows(self, workflows: Iterable[Workflow]) -> None:
        """Adds new versions. A published version never changes, because transactions are pinned to it."""
        with self._write() as db:
            for workflow in workflows:
                stored = self._workflow(db, workflow.id, workflow.version)
                if stored is None:
                    db.execute(insert(WorkflowRow).values(
                        id=workflow.id, version=workflow.version, data=workflow.model_dump_json()))
                elif stored != workflow:
                    raise WorkflowError(
                        f"{workflow.id} version {workflow.version} is already in use with other steps. Raise its version.")

    @staticmethod
    def _workflow(db: Any, name: str, version: int) -> Optional[Workflow]:
        data = db.scalar(select(WorkflowRow.data).where(WorkflowRow.id == name, WorkflowRow.version == version))
        return Workflow.model_validate_json(data) if data else None

    def record_snapshot(self, workspace: str, source: str, snapshot: ServiceSnapshot) -> bool:
        """A delayed delivery must never replace a newer sample."""
        sampled = snapshot.sampled_at.astimezone(timezone.utc)
        with self._write() as db:
            now = datetime.now(timezone.utc)
            if (sampled - now).total_seconds() > 30:
                raise ValueError("Sample time is ahead of the server clock")
            target = ServiceSnapshotRow
            scope = (target.workspace == workspace, target.source == source)
            previous = db.scalar(select(target.sampled_at).where(*scope))
            if previous and sampled <= datetime.fromisoformat(previous):
                return False
            values = dict(sampled_at=sampled.isoformat(), received_at=now.isoformat(),
                          data=snapshot.model_dump_json())
            if previous:
                db.execute(update(target).where(*scope).values(**values))
            else:
                db.execute(insert(target).values(workspace=workspace, source=source, **values))
        return True

    def snapshots(self, workspace: str) -> list[dict]:
        with self._engine.connect() as db:
            rows = db.execute(select(ServiceSnapshotRow).where(
                ServiceSnapshotRow.workspace == workspace).order_by(ServiceSnapshotRow.source)).all()
        now = datetime.now(timezone.utc)
        return [
            {"source": row.source, "sampled_at": row.sampled_at, "received_at": row.received_at,
             "stale": (now - datetime.fromisoformat(row.sampled_at)).total_seconds() > 90,
             "services": json.loads(row.data)["services"]}
            for row in rows
        ]

    def record(self, workspace: str, source: str, event: Event) -> bool:
        """Stores the event and returns True, or returns False for an identical replay."""
        body = event.canonical()
        conflict = None
        with self._write() as db:
            same_id = db.execute(select(EventRow).where(
                EventRow.workspace == workspace, EventRow.source == source, EventRow.event_id == event.event_id)).first()
            if same_id and same_id.data == body:
                return False
            workflow = self._workflow(db, event.workflow, event.workflow_version)
            if workflow is None:
                raise UnknownWorkflow("Unknown workflow or unsupported version")
            if event.operation not in workflow.steps:
                raise UnknownWorkflow("Unknown operation for this workflow version")
            here = (workspace, event.workflow, event.transaction_id)
            pinned = db.scalar(select(TransactionRow.version).where(_of(TransactionRow, *here)))
            if same_id:
                conflict = "This event ID was already used with different content"
            elif pinned not in (None, event.workflow_version):
                conflict = f"This transaction started with workflow version {pinned}"
            elif db.scalar(select(EventRow.event_id).where(
                    _of(EventRow, *here), EventRow.sequence == event.sequence)) is not None:
                conflict = "Another event already has this sequence number"
            if conflict is None:
                if pinned is None:
                    db.execute(insert(TransactionRow).values(
                        workspace=workspace, workflow=event.workflow, transaction_id=event.transaction_id,
                        version=event.workflow_version, updated_at=_now()))
                db.execute(insert(EventRow).values(
                    workspace=workspace, source=source, event_id=event.event_id, workflow=event.workflow,
                    transaction_id=event.transaction_id, sequence=event.sequence, data=body, received_at=_now()))
                self._touch(db, here)
            else:
                # Both the transaction that owns the evidence and the one claimed now need a person's review.
                affected = {here} if pinned is not None else set()
                if same_id:
                    affected.add((workspace, same_id.workflow, same_id.transaction_id))
                for owner in affected:
                    db.execute(insert(ConflictRow).prefix_with("OR IGNORE").values(
                        workspace=owner[0], workflow=owner[1], transaction_id=owner[2],
                        digest=sha256(f"{source}\n{body}".encode()).hexdigest(),
                        source=source, reason=conflict, data=body, received_at=_now()))
                    self._touch(db, owner)
        if conflict:  # raised after the commit, so that the refusal itself is kept
            raise EventConflict(conflict)
        return True

    @staticmethod
    def _touch(db: Any, owner: Any) -> None:
        db.execute(TransactionRow.__table__.update().where(_of(TransactionRow, *owner)).values(updated_at=_now()))

    def list(self, workspace: str, limit: int, offset: int) -> Dict[str, Any]:
        """The most recently changed transactions first."""
        mine = TransactionRow.workspace == workspace
        with self._engine.connect() as db:
            total = db.scalar(select(func.count()).select_from(TransactionRow).where(mine))
            rows = db.execute(select(TransactionRow).where(mine).order_by(
                TransactionRow.updated_at.desc(), TransactionRow.workflow, TransactionRow.transaction_id,
            ).limit(limit).offset(offset)).all()
            return {"items": self._summaries(db, workspace, rows), "total": total}

    def get(self, workspace: str, workflow: str, transaction_id: str) -> Optional[Dict[str, Any]]:
        here = (workspace, workflow, transaction_id)
        with self._engine.connect() as db:
            row = db.execute(select(TransactionRow).where(_of(TransactionRow, *here))).first()
            if row is None:
                return None
            events = db.execute(select(EventRow).where(_of(EventRow, *here)).order_by(EventRow.sequence)).all()
            conflicts = db.execute(select(ConflictRow).where(_of(ConflictRow, *here)).order_by(ConflictRow.received_at)).all()
            return {
                **self._summaries(db, workspace, [row])[0],
                "timeline": [self._entry(event) for event in events],
                "conflicts": [{**self._entry(item), "reason": item.reason} for item in conflicts],
            }

    @staticmethod
    def _entry(row: Any) -> Dict[str, Any]:
        event = json.loads(row.data)
        return {**{key: event[key] for key in ("event_id", "sequence", "operation", "status", "occurred_at", "evidence_ref")},
                "source": row.source, "received_at": row.received_at}

    def _summaries(self, db: Any, workspace: str, rows: List[Any]) -> List[Dict[str, Any]]:
        if not rows:
            return []
        keys = [(row.workflow, row.transaction_id) for row in rows]
        events, conflicts, workflows = defaultdict(list), defaultdict(int), {}
        for name, transaction, data in db.execute(select(EventRow.workflow, EventRow.transaction_id, EventRow.data).where(
                EventRow.workspace == workspace, tuple_(EventRow.workflow, EventRow.transaction_id).in_(keys))):
            events[name, transaction].append(Event.model_validate_json(data))
        for name, transaction in db.execute(select(ConflictRow.workflow, ConflictRow.transaction_id).where(
                ConflictRow.workspace == workspace, tuple_(ConflictRow.workflow, ConflictRow.transaction_id).in_(keys))):
            conflicts[name, transaction] += 1
        for name, version in {(row.workflow, row.version) for row in rows}:
            workflows[name, version] = self._workflow(db, name, version)
        return [{
            "transaction_id": row.transaction_id, "workflow": row.workflow, "workflow_version": row.version,
            "updated_at": row.updated_at,
            **derive(workflows[row.workflow, row.version], events[row.workflow, row.transaction_id],
                     conflicts[row.workflow, row.transaction_id]),
        } for row in rows]
