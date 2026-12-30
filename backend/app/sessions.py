"""Single-process browser sessions for the Exhibit API."""
import hmac
from hashlib import sha256
import os
import secrets
import time
from dataclasses import dataclass
from threading import Lock
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from .auth import identify, load_reviewers

router = APIRouter(prefix="/api/v1/session", tags=["session"])
COOKIE = "exhibit_session"
LIFETIME = 8 * 3600
Role = Literal["viewer", "reviewer", "operator", "lab_operator"]
ROLES = ("viewer", "reviewer", "operator", "lab_operator")


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=1024)


class SessionInfo(BaseModel):
    actor_id: str
    roles: list[Role]
    csrf_token: str


@dataclass(frozen=True)
class Session:
    actor: str
    credential_digest: bytes
    csrf: str
    expires: float


class Sessions:
    def __init__(self):
        self.lock = Lock()
        self.active: dict[str, Session] = {}

    def issue(self, previous: str, actor: str, credential: str):
        key = secrets.token_urlsafe(32)
        now = time.monotonic()
        session = Session(actor, sha256(credential.encode()).digest(), secrets.token_urlsafe(32), now + LIFETIME)
        with self.lock:
            self.active.pop(previous, None)
            self.active = {k: v for k, v in self.active.items() if v.expires > now}
            self.active[key] = session
        return key, session

    def get(self, key: str):
        with self.lock:
            session = self.active.get(key)
            if session and (session.expires <= time.monotonic() or
                            not any(name == session.actor and hmac.compare_digest(
                                sha256(token.encode()).digest(), session.credential_digest)
                                for token, name in load_reviewers().items())):
                self.active.pop(key)
                return None
            return session

    def revoke(self, key: str):
        with self.lock:
            self.active.pop(key, None)


def roles_for(actor: str) -> list[Role]:
    # Existing reviewer credentials have operator privileges unless explicitly scoped.
    configured = os.getenv("EXHIBIT_ROLES", "")
    if not configured:
        return ["viewer", "reviewer", "operator"]
    roles = set()
    for entry in configured.split(","):
        name, _, role = entry.partition(":")
        if name.strip() == actor:
            roles.add(role.strip())
    if not roles or not roles.issubset(ROLES):
        raise HTTPException(403, "No authorized role")
    return [role for role in ROLES if role in roles]


def check_origin(request: Request):
    origin = request.headers.get("origin")
    expected = os.getenv("FRONTEND_ORIGIN", "http://localhost:3000").rstrip("/")
    if origin is not None and origin != expected:
        raise HTTPException(403, "Untrusted origin")
    if request.headers.get("sec-fetch-site") in ("cross-site", "same-site"):
        raise HTTPException(403, "Same-origin request required")


def current(request: Request) -> Session:
    session = request.app.state.sessions.get(request.cookies.get(COOKIE, ""))
    if not session:
        raise HTTPException(401, "Sign in required")
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        check_origin(request)
        supplied = request.headers.get("x-csrf-token", "")
        if not hmac.compare_digest(session.csrf.encode(), supplied.encode()):
            raise HTTPException(403, "Invalid CSRF token")
    return session


def info(session: Session) -> SessionInfo:
    return SessionInfo(actor_id=session.actor, roles=roles_for(session.actor), csrf_token=session.csrf)


@router.post("")
def login(body: Login, request: Request, response: Response) -> SessionInfo:
    check_origin(request)
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise HTTPException(415, "JSON required")
    actor = identify("Bearer " + body.password)
    if not actor or actor != body.username:
        raise HTTPException(401, "Invalid credentials")
    roles_for(actor)
    key, session = request.app.state.sessions.issue(request.cookies.get(COOKIE, ""), actor, body.password.strip())
    origin = os.getenv("FRONTEND_ORIGIN", "http://localhost:3000").rstrip("/")
    local = origin in ("http://localhost:3000", "http://127.0.0.1:3000")
    response.set_cookie(COOKIE, key, httponly=True, secure=not local, samesite="strict",
                        path="/api", max_age=LIFETIME)
    response.headers["Cache-Control"] = "no-store"
    return info(session)


@router.get("")
def get_session(request: Request, response: Response) -> SessionInfo:
    check_origin(request)
    response.headers["Cache-Control"] = "no-store"
    return info(current(request))


@router.delete("", status_code=204)
def logout(request: Request, response: Response):
    current(request)
    request.app.state.sessions.revoke(request.cookies[COOKIE])
    response.delete_cookie(COOKIE, path="/api", httponly=True, samesite="strict")
    response.headers["Cache-Control"] = "no-store"


def authorize(request: Request):
    """Apply the same identity and scope checks to legacy routes and v1."""
    route = request.scope["route"].path
    if route in ("/health", "/ready", "/api/v1/alerts/webhook", "/api/alerts/alertmanager", "/api/v1/transactions/events"):
        return
    if COOKIE in request.cookies:
        check_origin(request)
        actor = current(request).actor
    else:
        actor = identify(request.headers.get("authorization"))
        if not actor:
            raise HTTPException(401 if load_reviewers() else 503, "Sign in required")
    roles = roles_for(actor)
    request.state.actor = actor
    if route.startswith("/api/lab"):
        allowed = "lab_operator" in roles
    elif request.method == "GET":
        allowed = True
    elif route.endswith("/review"):
        allowed = "reviewer" in roles
    else:
        allowed = "operator" in roles
    if not allowed:
        raise HTTPException(403, "Insufficient role")
