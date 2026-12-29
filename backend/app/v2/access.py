"""Who may send and who may read. Both answers name one workspace, which a caller can never choose.

    EXHIBIT_V2_SOURCES=acme/billing@staging:token-of-32-characters-or-more,...
    EXHIBIT_V2_MEMBERS=alice:acme,bob:globex

A source belongs to one environment. Without @environment that is "default".
"""

from __future__ import annotations

import hmac
import os
import re
from typing import Dict, Mapping, NamedTuple, Optional, Tuple

from fastapi import HTTPException

from ..auth import load_reviewers
from ..sessions import roles_for
from .base import SYSTEM

MIN_TOKEN_LENGTH = 32
NAME = r"[a-z][a-z0-9_-]{0,63}"
KEY_PERMISSIONS = ("events", "service_snapshots")  # all that an API key can ever be allowed to send
OTHER_TOKENS = ("EVENT_TOKEN", "LAB_READ_TOKEN", "LAB_EXEC_TOKEN", "ALERTMANAGER_TOKEN", "OBSERVE_TOKEN")


class ConfigError(ValueError):
    """V2 is switched on but its settings cannot be used. Messages never contain a token."""


class Source(NamedTuple):
    workspace: str
    name: str
    environment: str = "default"
    permissions: Tuple[str, ...] = (*KEY_PERMISSIONS, "observations")


def load_sources(env: Mapping[str, str] = os.environ) -> Dict[str, Source]:
    taken = set(load_reviewers(env.get("EXHIBIT_REVIEWERS", ""))) | {env.get(name) for name in OTHER_TOKENS}
    sources: Dict[str, Source] = {}
    for number, item in enumerate(filter(str.strip, env.get("EXHIBIT_V2_SOURCES", "").split(",")), 1):
        name, _, token = item.strip().partition(":")
        match = re.fullmatch(f"({NAME})/({NAME})(?:@({NAME}))?", name.strip())
        token = token.strip()
        if not match:
            raise ConfigError(f"EXHIBIT_V2_SOURCES entry {number} must look like workspace/source:token or workspace/source@environment:token")
        if len(token) < MIN_TOKEN_LENGTH:
            raise ConfigError(f"EXHIBIT_V2_SOURCES entry {number} needs a token of at least {MIN_TOKEN_LENGTH} characters")
        if token in taken:
            raise ConfigError(f"EXHIBIT_V2_SOURCES entry {number} reuses a token that has another purpose")
        taken.add(token)
        source = Source(*match.groups(default="default"))
        if any((s.workspace, s.name) == (source.workspace, source.name) and s != source for s in sources.values()):
            raise ConfigError(f"EXHIBIT_V2_SOURCES entry {number} puts one source in two environments")
        sources[token] = source
    return sources


def owner() -> str:
    """The workspace that the settings of this server belong to, such as its repositories."""
    return os.getenv("EXHIBIT_WORKSPACE", "").strip() or "default"


def load_members(env: Mapping[str, str] = os.environ) -> Dict[str, str]:
    members: Dict[str, str] = {}
    for number, item in enumerate(filter(str.strip, env.get("EXHIBIT_V2_MEMBERS", "").split(",")), 1):
        actor, _, workspace = (part.strip() for part in item.partition(":"))
        if not actor or not re.fullmatch(NAME, workspace):
            raise ConfigError(f"EXHIBIT_V2_MEMBERS entry {number} must look like name:workspace")
        if actor == SYSTEM:
            raise ConfigError(f"EXHIBIT_V2_MEMBERS entry {number} uses the name of Exhibit's own steps")
        if members.setdefault(actor, workspace) != workspace:
            raise ConfigError(f"EXHIBIT_V2_MEMBERS entry {number} puts one person in two workspaces")
    # Single-team deployments share one workspace. Explicit mappings stay
    # authoritative so a multi-workspace deployment never grants extra access.
    if not members:
        workspace = env.get("EXHIBIT_WORKSPACE", "").strip() or "default"
        if not re.fullmatch(NAME, workspace):
            raise ConfigError("EXHIBIT_WORKSPACE must be a lowercase workspace slug")
        for actor in load_reviewers(env.get("EXHIBIT_REVIEWERS", "")).values():
            if actor != SYSTEM:
                members[actor] = workspace
    return members


def identify_source(authorization: str, sources: Mapping[str, Source]) -> Optional[Source]:
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer":
        return None
    found = None
    for known, source in sources.items():
        if hmac.compare_digest(known.encode(), token.strip().encode()):
            found = source
    return found


def may_review(members: Mapping[str, str], actor: str, workspace: str) -> bool:
    """Whether this person could approve right now. Asked again when an approved change is about to be sent."""
    try:
        return (members.get(actor) == workspace and actor in load_reviewers().values()
                and "reviewer" in roles_for(actor))
    except HTTPException:
        return False
