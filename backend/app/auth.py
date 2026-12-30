"""Reviewer authentication for decisions and actions.

Reviewers are configured server-side:

    EXHIBIT_REVIEWERS=alice:long-random-token,bob:another-long-random-token

Requests send `Authorization: Bearer <token>`. With no reviewers configured,
protected endpoints refuse every request (fail closed).
"""

from __future__ import annotations

import hmac
import os
import re
from typing import Dict, Optional

from fastapi import Header, HTTPException, Request

MIN_TOKEN_LENGTH = 16
_NOT_A_TOKEN = re.compile(r"\s|\$[({]|`")


def load_reviewers(raw: Optional[str] = None) -> Dict[str, str]:
    """Parse EXHIBIT_REVIEWERS into {token: name}. Unsafe tokens are ignored, so nobody can sign in with them.

    Unsafe: shorter than 16 characters, shared by two entries, or a command such as $(openssl rand -hex 16)
    that was pasted into .env, where nothing runs it. Its text is public, so it is no secret.
    """
    raw = os.getenv("EXHIBIT_REVIEWERS", "") if raw is None else raw
    reviewers: Dict[str, str] = {}
    shared = set()
    for item in raw.split(","):
        name, sep, token = item.strip().partition(":")
        name, token = name.strip(), token.strip()
        if not sep or not name or len(token) < MIN_TOKEN_LENGTH or _NOT_A_TOKEN.search(token):
            continue
        if token in reviewers:
            shared.add(token)
        reviewers[token] = name
    return {token: name for token, name in reviewers.items() if token not in shared}


def identify(authorization: Optional[str], reviewers: Optional[Dict[str, str]] = None) -> Optional[str]:
    """Return the reviewer name for a bearer token, or None."""
    if not authorization:
        return None
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        return None
    reviewers = load_reviewers() if reviewers is None else reviewers
    for known, name in reviewers.items():
        if hmac.compare_digest(known.encode(), token.strip().encode()):
            return name
    return None


def require_reviewer(request: Request, authorization: Optional[str] = Header(default=None)) -> str:
    """FastAPI dependency: the authenticated reviewer's name, or 401/503."""
    if hasattr(request.state, "actor"):
        return request.state.actor
    reviewers = load_reviewers()
    if not reviewers:
        raise HTTPException(
            status_code=503,
            detail="Reviewer sign-in is not configured on the backend. Set EXHIBIT_REVIEWERS in .env.",
        )
    name = identify(authorization, reviewers)
    if not name:
        raise HTTPException(
            status_code=401,
            detail="Sign in as a reviewer to do this: enter your reviewer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return name


def optional_reviewer(request: Request, authorization: Optional[str] = Header(default=None)) -> Optional[str]:
    """FastAPI dependency: the reviewer's name if a valid token was sent, else None."""
    return getattr(request.state, "actor", None) or identify(authorization)
