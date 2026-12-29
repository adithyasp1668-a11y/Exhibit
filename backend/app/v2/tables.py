"""V2 tables. They have their own metadata, so a V1-only database never gains them.

VERSION is the schema version. upgrade() brings an older database up to it: it only adds tables and columns, and
every new column has a default. No stored row is changed or removed.
"""

from __future__ import annotations

from typing import Optional

from sqlalchemy import Engine, Index, Integer, Text, inspect, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

VERSION = 4


class V2Base(DeclarativeBase):
    pass


class WorkflowRow(V2Base):
    __tablename__ = "v2_workflows"
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    data: Mapped[str] = mapped_column(Text)


class TransactionRow(V2Base):
    """Holds the workflow version that a transaction started with."""

    __tablename__ = "v2_transactions"
    workspace: Mapped[str] = mapped_column(Text, primary_key=True)
    workflow: Mapped[str] = mapped_column(Text, primary_key=True)
    transaction_id: Mapped[str] = mapped_column(Text, primary_key=True)
    version: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[str] = mapped_column(Text)
    # Since schema version 2.
    environment: Mapped[str] = mapped_column(Text, server_default="default")
    state: Mapped[str] = mapped_column(Text, server_default="")  # as derived from the events at state_at
    state_at: Mapped[str] = mapped_column(Text, server_default="")  # differs from updated_at when older code wrote last
    outcome: Mapped[Optional[str]] = mapped_column(Text)  # what a person recorded
    outcome_at: Mapped[Optional[str]] = mapped_column(Text)  # the updated_at it was based on. It lapses with a newer event


class EventRow(V2Base):
    __tablename__ = "v2_events"
    __table_args__ = (
        Index("v2_one_event_per_sequence", "workspace", "workflow", "transaction_id", "sequence", unique=True),
    )
    workspace: Mapped[str] = mapped_column(Text, primary_key=True)
    source: Mapped[str] = mapped_column(Text, primary_key=True)
    event_id: Mapped[str] = mapped_column(Text, primary_key=True)
    workflow: Mapped[str] = mapped_column(Text)
    transaction_id: Mapped[str] = mapped_column(Text)
    sequence: Mapped[int] = mapped_column(Integer)
    data: Mapped[str] = mapped_column(Text)
    received_at: Mapped[str] = mapped_column(Text)


class ConflictRow(V2Base):
    """A refused event that contradicts a transaction. The stored evidence is never replaced by it."""

    __tablename__ = "v2_conflicts"
    workspace: Mapped[str] = mapped_column(Text, primary_key=True)
    workflow: Mapped[str] = mapped_column(Text, primary_key=True)
    transaction_id: Mapped[str] = mapped_column(Text, primary_key=True)
    digest: Mapped[str] = mapped_column(Text, primary_key=True)
    source: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    data: Mapped[str] = mapped_column(Text)
    received_at: Mapped[str] = mapped_column(Text)


class ServiceSnapshotRow(V2Base):
    """Only the latest report from each source is retained."""
    __tablename__ = "v2_service_snapshots"
    workspace: Mapped[str] = mapped_column(Text, primary_key=True)
    source: Mapped[str] = mapped_column(Text, primary_key=True)
    sampled_at: Mapped[str] = mapped_column(Text)
    received_at: Mapped[str] = mapped_column(Text)
    data: Mapped[str] = mapped_column(Text)


class ApiKeyRow(V2Base):
    """A revoked key keeps its row, so it stays visible who created and revoked it. The key itself is not stored."""

    __tablename__ = "v2_api_keys"
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    workspace: Mapped[str] = mapped_column(Text, index=True)
    source: Mapped[str] = mapped_column(Text)
    digest: Mapped[str] = mapped_column(Text, unique=True)
    hint: Mapped[str] = mapped_column(Text)
    created_by: Mapped[str] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[Optional[str]] = mapped_column(Text)
    last_used_at: Mapped[Optional[str]] = mapped_column(Text)
    revoked_by: Mapped[Optional[str]] = mapped_column(Text)
    revoked_at: Mapped[Optional[str]] = mapped_column(Text)
    # Since schema version 4. Older keys keep what they could do.
    environment: Mapped[str] = mapped_column(Text, server_default="default")
    permissions: Mapped[str] = mapped_column(Text, server_default="events service_snapshots")


class ObservationRow(V2Base):
    __tablename__ = "v2_observations"
    __table_args__ = (Index("v2_observations_by_time", "workspace", "environment", "service", "observed_at"),)
    workspace: Mapped[str] = mapped_column(Text, primary_key=True)
    source: Mapped[str] = mapped_column(Text, primary_key=True)
    evidence_id: Mapped[str] = mapped_column(Text, primary_key=True)
    environment: Mapped[str] = mapped_column(Text)
    service: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)
    observed_at: Mapped[str] = mapped_column(Text)
    received_at: Mapped[str] = mapped_column(Text)
    data: Mapped[str] = mapped_column(Text)


class IncidentRow(V2Base):
    """One incident per failing step of a workflow in one environment, however many transactions it hits.

    An incident that monitoring opened has a service instead. Its workflow and step are empty, and no transaction joins it.
    """

    __tablename__ = "v2_incidents"
    __table_args__ = (
        # A second open incident for the same failure is refused by the database itself.
        Index("v2_one_open_incident", "workspace", "environment", "workflow", "step", "service", unique=True,
              sqlite_where=text("closed_at IS NULL")),
    )
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    workspace: Mapped[str] = mapped_column(Text)
    environment: Mapped[str] = mapped_column(Text)
    workflow: Mapped[str] = mapped_column(Text)
    step: Mapped[str] = mapped_column(Text)
    problem: Mapped[str] = mapped_column(Text)
    opened_at: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[str] = mapped_column(Text)
    closed_at: Mapped[Optional[str]] = mapped_column(Text)
    # The investigation runs once, so it lives on the incident: waiting, running, done or failed.
    job: Mapped[str] = mapped_column(Text, server_default="waiting")
    job_detail: Mapped[str] = mapped_column(Text, server_default="")
    report: Mapped[Optional[str]] = mapped_column(Text)
    review: Mapped[Optional[str]] = mapped_column(Text)
    service: Mapped[str] = mapped_column(Text, server_default="")  # since schema version 3
    # Since schema version 4: how the investigation decided, and the fingerprint of the failure as it was then.
    analysis: Mapped[Optional[str]] = mapped_column(Text)
    fingerprint: Mapped[Optional[str]] = mapped_column(Text)


class AffectedRow(V2Base):
    __tablename__ = "v2_incident_transactions"
    incident_id: Mapped[str] = mapped_column(Text, primary_key=True)
    workspace: Mapped[str] = mapped_column(Text, primary_key=True)
    workflow: Mapped[str] = mapped_column(Text, primary_key=True)
    transaction_id: Mapped[str] = mapped_column(Text, primary_key=True)
    joined_at: Mapped[str] = mapped_column(Text)


class PlanRow(V2Base):
    __tablename__ = "v2_plans"
    __table_args__ = (
        # A second live change of the same service is refused by the database itself.
        Index("v2_one_live_change", "workspace", "environment", "service", unique=True,
              sqlite_where=text("state IN ('approved', 'executing', 'unknown', 'applied')")),
    )
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    workspace: Mapped[str] = mapped_column(Text)
    environment: Mapped[str] = mapped_column(Text)
    service: Mapped[str] = mapped_column(Text)
    incident_id: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[str] = mapped_column(Text)
    data: Mapped[str] = mapped_column(Text)


class ResolutionRow(V2Base):
    """A change that a source proved to work, for a cause that a person confirmed. Its history is in the audit trail."""

    __tablename__ = "v2_resolutions"
    __table_args__ = (Index("v2_resolutions_by_fingerprint", "workspace", "environment", "fingerprint", "version"),)
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    workspace: Mapped[str] = mapped_column(Text)
    environment: Mapped[str] = mapped_column(Text)
    fingerprint: Mapped[str] = mapped_column(Text)
    version: Mapped[str] = mapped_column(Text)
    incident_id: Mapped[str] = mapped_column(Text)
    plan_id: Mapped[str] = mapped_column(Text, unique=True)
    service: Mapped[str] = mapped_column(Text)
    verified_at: Mapped[str] = mapped_column(Text)
    data: Mapped[str] = mapped_column(Text)
    withdrawn_at: Mapped[Optional[str]] = mapped_column(Text)
    withdrawn_reason: Mapped[str] = mapped_column(Text, server_default="")


class ExperimentRow(V2Base):
    __tablename__ = "v2_experiments"
    __table_args__ = (
        # A second experiment in the same environment is refused by the database itself.
        Index("v2_one_experiment", "workspace", "environment", unique=True, sqlite_where=text("finished_at IS NULL")),
    )
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    workspace: Mapped[str] = mapped_column(Text)
    environment: Mapped[str] = mapped_column(Text)
    scenario_id: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    detail: Mapped[str] = mapped_column(Text, server_default="")
    reason: Mapped[str] = mapped_column(Text)
    authorized_by: Mapped[str] = mapped_column(Text)
    started_at: Mapped[str] = mapped_column(Text)
    ends_at: Mapped[str] = mapped_column(Text)
    finished_at: Mapped[Optional[str]] = mapped_column(Text)


class AuditRow(V2Base):
    __tablename__ = "v2_audit"
    __table_args__ = {"sqlite_autoincrement": True}
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    workspace: Mapped[str] = mapped_column(Text, index=True)
    environment: Mapped[str] = mapped_column(Text)
    incident_id: Mapped[Optional[str]] = mapped_column(Text)
    plan_id: Mapped[Optional[str]] = mapped_column(Text)
    actor: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)
    result: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    data: Mapped[str] = mapped_column(Text)
    occurred_at: Mapped[str] = mapped_column(Text)


class SchemaRow(V2Base):
    __tablename__ = "v2_schema"
    version: Mapped[int] = mapped_column(Integer, primary_key=True)


class NewerSchema(RuntimeError):
    """The database was written by newer code. Refused, because this code does not know its rules."""


def upgrade(engine: Engine) -> None:
    known = inspect(engine)
    with engine.connect() as db:
        stored = db.scalar(text("SELECT max(version) FROM v2_schema")) if known.has_table("v2_schema") else None
    if stored and stored > VERSION:
        raise NewerSchema(f"The V2 tables have schema version {stored}. This code knows version {VERSION}.")
    have = {table.name: {column["name"] for column in known.get_columns(table.name)}
            for table in (TransactionRow.__table__, IncidentRow.__table__, ApiKeyRow.__table__) if known.has_table(table.name)}
    V2Base.metadata.create_all(engine)
    with engine.execution_options(writes=True).begin() as db:
        for name, columns in have.items():
            for column in V2Base.metadata.tables[name].columns:
                if column.name not in columns:
                    default = f" NOT NULL DEFAULT '{column.server_default.arg}'" if column.server_default else ""
                    db.exec_driver_sql(f"ALTER TABLE {name} ADD COLUMN {column.name} TEXT{default}")
        if "service" not in have.get(IncidentRow.__tablename__, {"service"}):  # the index from version 2 knows no service
            index, = IncidentRow.__table__.indexes
            index.drop(db)
            index.create(db)
        for change in ("UPDATE", "DELETE"):
            db.exec_driver_sql(
                f"CREATE TRIGGER IF NOT EXISTS v2_audit_no_{change.lower()} BEFORE {change} ON v2_audit "
                "BEGIN SELECT RAISE(ABORT, 'The audit trail cannot be changed'); END")
        db.exec_driver_sql(f"INSERT OR IGNORE INTO v2_schema (version) VALUES ({VERSION})")


class GitHubConnectionRow(V2Base):
    __tablename__ = "v2_github_connections"
    workspace: Mapped[str] = mapped_column(Text, primary_key=True)
    installation: Mapped[str] = mapped_column(Text)
    repositories: Mapped[str] = mapped_column(Text)


class GitHubGrantRow(V2Base):
    __tablename__ = "v2_github_grants"
    workspace: Mapped[str] = mapped_column(Text, primary_key=True)
    actor: Mapped[str] = mapped_column(Text)
    session: Mapped[str] = mapped_column(Text)
    digest: Mapped[str] = mapped_column(Text)
    verifier: Mapped[str] = mapped_column(Text)
    installation: Mapped[str] = mapped_column(Text)
    expires: Mapped[int] = mapped_column(Integer)
