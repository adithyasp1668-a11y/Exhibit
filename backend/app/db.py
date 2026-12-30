"""SQLite tables and connections, through SQLAlchemy. Only store.py uses this module.

Case files are stored whole as JSON, because they are read and written whole.
Transactions have real columns, because they are filtered and counted.
"""

from __future__ import annotations

import sqlite3
from typing import Any, Optional

from sqlalchemy import URL, Connection, Engine, Index, Integer, Text, create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.pool import NullPool


class Base(DeclarativeBase):
    pass


class PurchaseEvent(Base):
    __tablename__ = "purchase_events"
    __table_args__ = (Index("purchase_sequence", "purchase", "seq", unique=True),)
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    purchase: Mapped[str] = mapped_column(Text)
    seq: Mapped[int] = mapped_column(Integer)
    data: Mapped[str] = mapped_column(Text)


class PurchaseConflict(Base):
    __tablename__ = "purchase_conflicts"
    digest: Mapped[str] = mapped_column(Text, primary_key=True)
    purchase: Mapped[str] = mapped_column(Text)
    data: Mapped[str] = mapped_column(Text)


class ShippingPlan(Base):
    __tablename__ = "shipping_plans"
    __table_args__ = (
        # A second retry of the same order is refused by the database itself.
        Index("one_claimed_retry_per_order", "purchase", unique=True, sqlite_where=text("state IN ('approved', 'submitted', 'verified')")),
    )
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    purchase: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    data: Mapped[str] = mapped_column(Text)


class Diagnosis(Base):
    __tablename__ = "purchase_findings"
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    data: Mapped[str] = mapped_column(Text)


class IncidentRow(Base):
    __tablename__ = "incidents"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    created_at: Mapped[str] = mapped_column(Text)
    data: Mapped[str] = mapped_column(Text)


class IncidentLinkRow(Base):
    """A reviewer's latest decision about two incidents. `first` sorts before `second`, so a pair has one row."""

    __tablename__ = "incident_links"

    first: Mapped[str] = mapped_column(Text, primary_key=True)
    second: Mapped[str] = mapped_column(Text, primary_key=True)
    state: Mapped[str] = mapped_column(Text)
    actor: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    decided_at: Mapped[str] = mapped_column(Text)


class AutopilotSwitchRow(Base):
    """Every time automatic fixes were turned on or stopped. The newest row counts."""

    __tablename__ = "autopilot_switches"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    running: Mapped[bool]
    changed_by: Mapped[str] = mapped_column(Text)
    changed_at: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)


class LabAnswerRow(Base):
    __tablename__ = "lab_answers"

    incident_id: Mapped[str] = mapped_column(Text, primary_key=True)
    truth: Mapped[str] = mapped_column(Text)


class ExhibitRow(Base):
    __tablename__ = "exhibits"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    incident_id: Mapped[str] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(Text)
    data: Mapped[str] = mapped_column(Text)


class ExhibitCounterRow(Base):
    __tablename__ = "exhibit_counters"

    prefix: Mapped[str] = mapped_column(Text, primary_key=True)
    last: Mapped[int] = mapped_column(Integer)


class AuditRow(Base):
    __tablename__ = "audit_log"
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    incident_id: Mapped[str] = mapped_column(Text)
    event_type: Mapped[str] = mapped_column(Text)
    payload: Mapped[str] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(Text)


class TransactionRow(Base):
    """One attempt by Exhibit to run a step. Written before the step starts, so a crash cannot hide it."""

    __tablename__ = "transactions"
    __table_args__ = (
        Index("ix_transactions_incident", "incident_id"),
        # A second running step on the same incident is refused by the database itself.
        Index("one_running_transaction_per_incident", "incident_id", unique=True, sqlite_where=text("status = 'running'")),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    incident_id: Mapped[str] = mapped_column(Text)
    action_id: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    actor: Mapped[str] = mapped_column(Text)
    command: Mapped[Optional[str]] = mapped_column(Text)
    started_at: Mapped[str] = mapped_column(Text)
    finished_at: Mapped[Optional[str]] = mapped_column(Text)
    detail: Mapped[Optional[str]] = mapped_column(Text)


def _configure(connection: sqlite3.Connection, _: Any) -> None:
    connection.isolation_level = None  # the driver must not open transactions itself; _begin does
    connection.execute("PRAGMA foreign_keys=ON").close()
    connection.execute("PRAGMA journal_mode=WAL").close()


def _begin(connection: Connection) -> None:
    writes = connection.get_execution_options().get("writes")
    # Taking the write lock first means a check and the change that depends on it cannot be separated.
    connection.exec_driver_sql("BEGIN IMMEDIATE" if writes else "BEGIN")


def open_database(path: str) -> Engine:
    """Open or create the database. Tables that an older database lacks are added; existing rows are untouched."""
    # No pool: every connection is closed after use, so the file is never held open on Windows.
    engine = create_engine(URL.create("sqlite", database=path), poolclass=NullPool)
    event.listen(engine, "connect", _configure)
    event.listen(engine, "begin", _begin)
    Base.metadata.create_all(engine)
    for index in ShippingPlan.__table__.indexes:
        index.create(engine, checkfirst=True)  # an older database has the table but not its index
    with engine.connect() as connection:
        for change in ("UPDATE", "DELETE"):
            connection.exec_driver_sql(
                f"CREATE TRIGGER IF NOT EXISTS audit_log_no_{change.lower()} BEFORE {change} ON audit_log "
                "BEGIN SELECT RAISE(ABORT, 'The audit trail cannot be changed'); END"
            )
        connection.commit()
    return engine
