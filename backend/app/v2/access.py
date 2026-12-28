"""Who may send and who may read. Both answers name one workspace, which a caller can never choose.

    EXHIBIT_V2_SOURCES=acme/billing:token-of-32-characters-or-more,...
    EXHIBIT_V2_MEMBERS=alice:acme,bob:globex
"""

from __future__ import annotations

import hmac
import os
import re
from typing import Dict, Mapping, NamedTuple, Optional

from ..auth import load_reviewers

MIN_TOKEN_LENGTH = 32
NAME = r"[a-z][a-z0-9_-]{0,63}"
OTHER_TOKENS = ("EVENT_TOKEN", "LAB_READ_TOKEN", "LAB_EXEC_TOKEN", "ALERTMANAGER_TOKEN", "OBSERVE_TOKEN")


class ConfigError(ValueError):
    """V2 is switched on but its settings cannot be used. Messages never contain a token."""


class Source(NamedTuple):
    workspace: str
    name: str


def load_sources(env: Mapping[str, str] = os.environ) -> Dict[str, Source]:
    taken = set(load_reviewers(env.get("EXHIBIT_REVIEWERS", ""))) | {env.get(name) for name in OTHER_TOKENS}
    sources: Dict[str, Source] = {}
    for number, item in enumerate(filter(str.strip, env.get("EXHIBIT_V2_SOURCES", "").split(",")), 1):
        name, _, token = item.strip().partition(":")
        match = re.fullmatch(f"({NAME})/({NAME})", name.strip())
        token = token.strip()
        if not match:
            raise ConfigError(f"EXHIBIT_V2_SOURCES entry {number} must look like workspace/source:token")
        if len(token) < MIN_TOKEN_LENGTH:
            raise ConfigError(f"EXHIBIT_V2_SOURCES entry {number} needs a token of at least {MIN_TOKEN_LENGTH} characters")
        if token in taken:
            raise ConfigError(f"EXHIBIT_V2_SOURCES entry {number} reuses a token that has another purpose")
        taken.add(token)
        sources[token] = Source(*match.groups())
    return sources


def load_members(env: Mapping[str, str] = os.environ) -> Dict[str, str]:
    members: Dict[str, str] = {}
    for number, item in enumerate(filter(str.strip, env.get("EXHIBIT_V2_MEMBERS", "").split(",")), 1):
        actor, _, workspace = (part.strip() for part in item.partition(":"))
        if not actor or not re.fullmatch(NAME, workspace):
            raise ConfigError(f"EXHIBIT_V2_MEMBERS entry {number} must look like name:workspace")
        if members.setdefault(actor, workspace) != workspace:
            raise ConfigError(f"EXHIBIT_V2_MEMBERS entry {number} puts one person in two workspaces")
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
