"""The only way out. A customer's executor (Member 4) tests and applies an approved change inside its own limits.

    POST {url}/v2/preview                 test the change in isolation. Changes nothing.
    POST {url}/v2/execute                 apply it once. The body is signed.
    GET  {url}/v2/operations/{plan_id}    what became of it

Exhibit sends typed fields only, never a command. The executor checks the scope, the signature and the expiry again.
Its answer is a claim: whether customers are served again is read from a source instead, see plans.py.
"""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

import httpx
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ..tools.redact import redact_text
from .access import ConfigError
from .contract import Change, Revision, TestResult
from .policy import Policy

PREVIEW_S, EXECUTE_S, LOOKUP_S = 60, 30, 10
transport: Optional[httpx.BaseTransport] = None  # tests put a stand-in here
Applied = Literal["applied", "in_progress", "refused", "unknown"]
# The contract says that these answers mean "nothing was changed". Any other failure leaves the outcome unknown.
REFUSED = (400, 401, 403, 409, 422)


class Ordered(BaseModel):
    """What the executor is asked to test."""
    model_config = ConfigDict(extra="forbid")
    plan_id: str
    workspace: str
    environment: str
    service: str
    base_revision: Revision
    change: Change


class Signed(Ordered):
    """What it is asked to apply. approval_assertion is the Ed25519 signature, in Base64, of all other fields as UTF-8
    JSON with sorted keys, ASCII escapes and no spaces. The executor has to check it, the expiry and its own limits."""
    kind: Literal["v2_change"]
    plan_digest: str
    preview_ref: str
    policy_revision: str
    approved_by: str
    approved_at: str
    expires_at: str
    approval_assertion: str


class Preview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan_id: str
    preview_ref: str = Field(min_length=1, max_length=128)
    base_revision: Revision
    tests: List[TestResult] = Field(min_length=1, max_length=20)
    rollback: str = Field(min_length=1, max_length=500)


class Operation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan_id: str
    state: Applied
    detail: str = Field(default="", max_length=300)


def _call(policy: Policy, method: str, path: str, body: Any, timeout: float) -> httpx.Response:
    try:
        token = policy.executor.token() if policy.executor else None
    except ConfigError as error:
        raise HTTPException(503, str(error)) from None
    if token is None:
        raise HTTPException(409, f"No executor is connected for {policy.environment}, so no change can be tested or sent.")
    with httpx.Client(transport=transport, timeout=timeout, trust_env=False, follow_redirects=False) as client:
        return client.request(method, policy.executor.url.rstrip("/") + path, json=body,
                              headers={"Authorization": f"Bearer {token}"})


def preview(policy: Policy, plan: Dict[str, Any]) -> Preview:
    try:
        answer = _call(policy, "POST", "/v2/preview", plan, PREVIEW_S)
        if answer.status_code in REFUSED:
            raise HTTPException(409, f"The executor refused to test this change (HTTP {answer.status_code}).")
        found = Preview.model_validate(answer.raise_for_status().json())
    except (httpx.HTTPError, ValidationError, ValueError):
        raise HTTPException(503, "The executor gave no usable test result. Nothing was changed.") from None
    if (found.plan_id, found.base_revision) != (plan["plan_id"], plan["base_revision"]):
        raise HTTPException(409, "The executor tested another plan or revision. Propose the change again.")
    found.rollback = redact_text(found.rollback)
    found.tests = [test.model_copy(update={"detail": redact_text(test.detail)[:500]}) for test in found.tests]
    return found


def _operation(plan_id: str, answer: httpx.Response) -> Operation:
    try:
        found = Operation.model_validate(answer.raise_for_status().json())
    except (httpx.HTTPError, ValidationError, ValueError):
        return Operation(plan_id=plan_id, state="unknown", detail="The executor's answer cannot be used.")
    if found.plan_id != plan_id:
        return Operation(plan_id=plan_id, state="unknown", detail="The executor answered about another plan.")
    return found.model_copy(update={"detail": redact_text(found.detail)})


def execute(policy: Policy, signed: Dict[str, Any]) -> Operation:
    """Called once per plan. A lost answer is unknown, never a reason to send again."""
    plan_id = signed["plan_id"]
    try:
        answer = _call(policy, "POST", "/v2/execute", signed, EXECUTE_S)
    except HTTPException as error:
        return Operation(plan_id=plan_id, state="refused", detail=f"Nothing was sent. {error.detail}"[:300])
    except (httpx.ConnectError, httpx.ConnectTimeout):
        return Operation(plan_id=plan_id, state="refused", detail="The executor could not be reached, so nothing was sent.")
    except httpx.HTTPError as error:
        return Operation(plan_id=plan_id, state="unknown", detail=f"The executor's answer was lost ({type(error).__name__}).")
    if answer.status_code in REFUSED:
        return Operation(plan_id=plan_id, state="refused", detail=f"The executor refused it (HTTP {answer.status_code}).")
    return _operation(plan_id, answer)


def lookup(policy: Policy, plan_id: str) -> Optional[Operation]:
    """What the executor recorded. None when it has no record. Never changes anything."""
    try:
        answer = _call(policy, "GET", f"/v2/operations/{plan_id}", None, LOOKUP_S)
    except (httpx.HTTPError, HTTPException):
        return Operation(plan_id=plan_id, state="unknown", detail="The executor cannot be asked right now.")
    return None if answer.status_code == 404 else _operation(plan_id, answer)
