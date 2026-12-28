"""What the customer allows per environment. Without a policy file, or without an entry in it, nothing can change.

    - workspace: acme
      environment: staging
      mode: controlled            # observe: read only. recommend: propose and test. controlled: also approve and send.
      services: [catalog]
      changes: [set_config]       # and/or deploy_revision
      config_keys: [DB_PORT]
      separate_approver: true     # the person who proposed a change may not approve it
      plan_valid_s: 900
      executor: {url: "http://127.0.0.1:8770", token_env: EXHIBIT_V2_EXECUTOR_TOKEN}

The file is read again for every decision, so a customer can pause at once by setting the mode to observe. Any change
to an entry gives it a new revision, and a plan is only valid under the revision it was made with. No model, event or
log text reaches this module.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Annotated, List, Literal, Optional
from urllib.parse import urlsplit

import yaml
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, ValidationError, model_validator

from ..auth import load_reviewers
from . import base
from .access import MIN_TOKEN_LENGTH, OTHER_TOKENS, ConfigError, load_sources
from .contract import ConfigKey, PlanIn, SetConfig, Slug, describe

ROOT = Path(__file__).resolve().parents[3]


class Executor(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    url: str
    token_env: Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]{0,63}$")]

    @model_validator(mode="after")
    def _private(self) -> "Executor":
        parts = urlsplit(self.url)
        local = parts.scheme == "http" and parts.hostname in ("127.0.0.1", "localhost", "::1")
        if not (parts.scheme == "https" or local) or not parts.hostname or parts.username or parts.query or parts.fragment:
            raise ValueError("the executor needs an https address, or http on this machine")
        return self

    def token(self) -> str:
        """The executor's own credential. Never one that means something else, because the executor sees it."""
        token = os.getenv(self.token_env, "")
        others = {*load_reviewers(), *load_sources(), *(os.getenv(name) for name in OTHER_TOKENS)}
        if len(token) < MIN_TOKEN_LENGTH or token in others:
            raise ConfigError(f"{self.token_env} must be a separate token of at least {MIN_TOKEN_LENGTH} characters")
        return token


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    workspace: Slug
    environment: Slug
    mode: Literal["observe", "recommend", "controlled"] = "observe"
    services: List[Slug] = Field(default_factory=list, max_length=50)
    changes: List[Literal["set_config", "deploy_revision"]] = Field(default_factory=list)
    config_keys: List[ConfigKey] = Field(default_factory=list, max_length=50)
    separate_approver: StrictBool = True
    plan_valid_s: Annotated[StrictInt, Field(ge=60, le=3600)] = 900
    executor: Optional[Executor] = None

    @property
    def revision(self) -> str:
        return base.digest(self.model_dump(mode="json"))[:16]

    def permits(self, plan: PlanIn) -> List[str]:
        """What this policy has against a change. Empty when nothing."""
        against = []
        if plan.service not in self.services:
            against.append(f"The policy does not allow changes of {plan.service} in {self.environment}.")
        if plan.change.type not in self.changes:
            against.append(f"The policy does not allow {plan.change.type} in {self.environment}.")
        if isinstance(plan.change, SetConfig) and plan.change.key not in self.config_keys:
            against.append(f"The policy does not allow changes of {plan.change.key}.")
        return against


def read() -> List[Policy]:
    name = os.getenv("EXHIBIT_V2_POLICY", "")
    if not name:
        return []
    path = ROOT / name
    try:
        rows = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(rows, list):
            raise ConfigError(f"{path.name}: must be a list of environments")
        policies = [Policy.model_validate(row) for row in rows]
    except ValidationError as error:
        raise ConfigError(f"{path.name}: {describe(error.errors())}") from None
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as error:
        raise ConfigError(f"{path.name}: cannot be read ({type(error).__name__})") from None
    if len({(p.workspace, p.environment) for p in policies}) != len(policies):
        raise ConfigError(f"{path.name}: an environment is listed twice")
    for policy in policies:
        if policy.executor:
            policy.executor.token()
    return policies


def find(workspace: str, environment: str) -> Policy:
    """The policy right now. A file that cannot be read allows nothing."""
    try:
        found = [p for p in read() if (p.workspace, p.environment) == (workspace, environment)]
    except ConfigError as error:
        raise HTTPException(503, f"The recovery policy cannot be used, so nothing may change. {error}") from None
    return found[0] if found else Policy(workspace=workspace, environment=environment)
