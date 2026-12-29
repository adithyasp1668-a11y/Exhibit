"""API keys that connected systems use to send data. People create and revoke them on the website.

A key belongs to one workspace. It is shown once, and only its digest is stored. The keys are 256 random
bits, so a plain SHA-256 digest cannot be guessed back into a key.
"""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from typing import Iterable, List, Literal, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Engine, insert, select, update

from .access import KEY_PERMISSIONS, NAME, Source
from .tables import ApiKeyRow

Permission = Literal["events", "service_snapshots"]
PREFIX = "exh_"
MAX_ACTIVE = 20
MAX_PER_SOURCE = 2  # the old key and its replacement, so a system can switch without losing data
USED_EVERY = timedelta(minutes=1)  # a busy sender must not cause a write for every request


class KeyLimit(Exception):
    """Too many keys are in use."""


class NewKey(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str = Field(pattern=f"^{NAME}$", description="The system that will use the key, for example production")
    expires_in_days: Optional[int] = Field(default=90, ge=1, le=365, description="null means it never expires")
    environment: str = Field(default="default", pattern=f"^{NAME}$", description="Where the system runs")
    permissions: Tuple[Permission, ...] = Field(default=KEY_PERMISSIONS, min_length=1, max_length=2, description="What the key may send")


class ApiKey(BaseModel):
    id: str
    source: str
    hint: str  # the first characters, to recognise a key without revealing it
    status: Literal["active", "expired", "revoked"]
    created_by: str
    created_at: str
    expires_at: Optional[str] = None
    last_used_at: Optional[str] = None
    revoked_by: Optional[str] = None
    revoked_at: Optional[str] = None
    environment: str = "default"
    permissions: List[Permission] = list(KEY_PERMISSIONS)


class CreatedKey(ApiKey):
    key: str  # never available again


class KeyList(BaseModel):
    workspace: str
    keys: List[ApiKey]


def _digest(key: str) -> str:
    return sha256(key.encode()).hexdigest()


def _live(now: datetime):
    # Times are all stored in UTC with microseconds, so they compare correctly as text.
    return ApiKeyRow.revoked_at.is_(None) & (ApiKeyRow.expires_at.is_(None) | (ApiKeyRow.expires_at > _text(now)))


def _text(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _show(row, now: datetime) -> dict:
    expired = row.expires_at is not None and row.expires_at <= _text(now)
    shown = {name: getattr(row, name) for name in ApiKey.model_fields if name not in ("status", "permissions")}
    return {**shown, "permissions": row.permissions.split(), "status": "revoked" if row.revoked_at else "expired" if expired else "active"}


class ApiKeys:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def _write(self):
        return self._engine.execution_options(writes=True).begin()

    def create(self, workspace: str, actor: str, wanted: NewKey, reserved: Iterable[str] = ()) -> CreatedKey:
        if wanted.source in set(reserved):
            raise KeyLimit(f"{wanted.source} is reserved by a server-configured source.")
        key = PREFIX + secrets.token_urlsafe(32)
        now = _now()
        expires = _text(now + timedelta(days=wanted.expires_in_days)) if wanted.expires_in_days else None
        row = dict(id=secrets.token_hex(8), workspace=workspace, source=wanted.source, digest=_digest(key),
                   hint=key[:len(PREFIX) + 4], created_by=actor, created_at=_text(now), expires_at=expires, environment=wanted.environment,
                   permissions=" ".join(sorted(set(wanted.permissions))))
        with self._write() as db:
            keys = db.execute(select(ApiKeyRow.source, ApiKeyRow.environment).where(ApiKeyRow.workspace == workspace, _live(now))).all()
            active = [source for source, _ in keys]
            if any(source == wanted.source and environment != wanted.environment for source, environment in keys):
                raise KeyLimit(f"{wanted.source} already has an active key for another environment. Use another name.")
            if active.count(wanted.source) >= MAX_PER_SOURCE:
                raise KeyLimit(f"{wanted.source} already has {MAX_PER_SOURCE} active keys. Revoke one first.")
            if len(active) >= MAX_ACTIVE:
                raise KeyLimit(f"This workspace already has {MAX_ACTIVE} active keys. Revoke one first.")
            db.execute(insert(ApiKeyRow).values(**row))
        shown = {name: value for name, value in row.items() if name in ApiKey.model_fields}
        shown["permissions"] = row["permissions"].split()
        return CreatedKey(**shown, status="active", key=key)

    def list(self, workspace: str) -> List[ApiKey]:
        now = _now()
        with self._engine.connect() as db:
            rows = db.execute(select(ApiKeyRow.__table__).where(ApiKeyRow.workspace == workspace)
                              .order_by(ApiKeyRow.created_at.desc())).all()
        return [ApiKey(**_show(row, now)) for row in rows]

    def revoke(self, workspace: str, key_id: str, actor: str) -> Optional[ApiKey]:
        """Takes effect on the next request. Revoking twice keeps the first person and time."""
        now = _now()
        mine = (ApiKeyRow.workspace == workspace) & (ApiKeyRow.id == key_id)
        with self._write() as db:
            db.execute(update(ApiKeyRow).where(mine, ApiKeyRow.revoked_at.is_(None))
                       .values(revoked_at=_text(now), revoked_by=actor))
            row = db.execute(select(ApiKeyRow.__table__).where(mine)).first()
        return ApiKey(**_show(row, now)) if row else None

    def identify(self, authorization: str) -> Optional[Source]:
        scheme, _, key = authorization.partition(" ")
        key = key.strip()
        if scheme.lower() != "bearer" or not key.startswith(PREFIX):
            return None
        now = _now()
        with self._engine.connect() as db:
            row = db.execute(select(ApiKeyRow.__table__).where(ApiKeyRow.digest == _digest(key), _live(now))).first()
        if row is None:
            return None
        if row.last_used_at is None or row.last_used_at <= _text(now - USED_EVERY):
            with self._write() as db:
                db.execute(update(ApiKeyRow).where(ApiKeyRow.id == row.id).values(last_used_at=_text(now)))
        return Source(row.workspace, row.source, row.environment, tuple(row.permissions.split()))
