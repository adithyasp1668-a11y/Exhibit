"""Incidents that share a root cause. The rules live in linking.py."""

from __future__ import annotations

from typing import List, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from .. import linking
from ..auth import require_reviewer
from ..cases import CaseError, CaseService, Conflict
from .deps import get_cases
from .errors import REVIEWER_ERRORS, errors

router = APIRouter(prefix="/api/incidents/{incident_id}/links", tags=["links"])


class LinkIn(BaseModel):
    decision: Literal["link", "unlink"]
    reason: str = Field(default="", max_length=2000)


@router.get("", response_model=List[linking.RelatedIncident], responses=errors(404))
def related_incidents(incident_id: str, cases: CaseService = Depends(get_cases)) -> List[linking.RelatedIncident]:
    """Linked, suggested and separated incidents, with the records from both cases that say why."""
    return linking.related(cases.store, cases.get(incident_id))


@router.post("/{other_id}/review", response_model=List[linking.RelatedIncident], responses=errors(400, 404, 409, *REVIEWER_ERRORS))
def review_link(
    incident_id: str, other_id: str, body: LinkIn, reviewer: str = Depends(require_reviewer), cases: CaseService = Depends(get_cases)
) -> List[linking.RelatedIncident]:
    """Links two incidents or takes them apart. Neither case changes; the decision is in the audit trail of both."""
    inc, other = cases.get(incident_id), cases.get(other_id)
    reason = body.reason.strip()
    if not reason:
        raise CaseError("Say why. It is saved with your decision")
    if not linking.can_link(inc, other):
        raise Conflict("These two incidents cannot be linked")
    with cases.store.unit() as unit:
        unit.decide_link(inc.id, other.id, "linked" if body.decision == "link" else "unlinked", reviewer, reason)
    return linking.related(cases.store, inc)
