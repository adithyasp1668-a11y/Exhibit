"""Comparing fixes before one is chosen. Running the chosen one goes through actions.py, like any other."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from ..auth import require_reviewer
from ..cases import CaseService
from ..schemas import ChooseFixIn, FixComparison, ProposedAction
from .deps import get_cases
from .errors import REVIEWER_ERRORS, errors

router = APIRouter(prefix="/api/incidents/{incident_id}/fixes", tags=["fixes"], responses=errors(403, 404, 409, *REVIEWER_ERRORS))


@router.post("/compare", response_model=FixComparison, responses=errors(400))
def compare_fixes(
    incident_id: str, reviewer: str = Depends(require_reviewer), cases: CaseService = Depends(get_cases)
) -> FixComparison:
    """Tries several fixes on copies of the simulated cluster and ranks them, best first. Nothing is changed or chosen."""
    return cases.compare_fixes(incident_id, reviewer)


@router.post("/choose", response_model=ProposedAction)
def choose_fix(
    incident_id: str, body: ChooseFixIn, reviewer: str = Depends(require_reviewer), cases: CaseService = Depends(get_cases)
) -> ProposedAction:
    """Makes a compared fix the case's action, under a new ID. It still needs a dry run and an approval."""
    return cases.choose_fix(incident_id, body.command, reviewer)
