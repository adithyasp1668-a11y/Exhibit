"""V2 tables. They have their own metadata, so a V1-only database never gains them."""

from __future__ import annotations

from sqlalchemy import Index, Integer, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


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
