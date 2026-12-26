"""The human approval gate. Every route needs a signed-in reviewer; the rules live in cases.py."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends

from ..auth import require_reviewer
from ..cases import CaseService
from ..schemas import ApproveIn, BlockIn, ProposedAction
from .deps import get_cases
from .errors import REVIEWER_ERRORS, errors

router = APIRouter(
    prefix="/api/incidents/{incident_id}/actions/{action_id}", tags=["actions"], responses=errors(404, 409, *REVIEWER_ERRORS)
)


@router.post("/simulate", response_model=ProposedAction, responses=errors(400, 403))
def simulate_incident_action(
    incident_id: str, action_id: str, reviewer: str = Depends(require_reviewer), cases: CaseService = Depends(get_cases)
) -> ProposedAction:
    """Tries the command on a copy of the simulated cluster. The result is `simulation` in the action; nothing is changed."""
    return cases.simulate(incident_id, action_id, reviewer)


@router.post("/dry-run", response_model=ProposedAction, responses=errors(400, 403))
def dry_run_incident_action(
    incident_id: str, action_id: str, reviewer: str = Depends(require_reviewer), cases: CaseService = Depends(get_cases)
) -> ProposedAction:
    return cases.dry_run(incident_id, action_id, reviewer)


@router.post("/approve", response_model=ProposedAction, responses=errors(400, 403))
def approve_incident_action(
    incident_id: str,
    action_id: str,
    body: Optional[ApproveIn] = None,
    reviewer: str = Depends(require_reviewer),
    cases: CaseService = Depends(get_cases),
) -> ProposedAction:
    """Runs the action. Needs a passing dry run and a reviewer other than the one who submitted the alert.

    If the latest trial run failed, it also needs a reason.
    """
    return cases.approve(incident_id, action_id, reviewer, body.reason if body else "")


@router.post("/block", response_model=ProposedAction, responses=errors(400))
def block_incident_action(
    incident_id: str,
    action_id: str,
    body: BlockIn,
    reviewer: str = Depends(require_reviewer),
    cases: CaseService = Depends(get_cases),
) -> ProposedAction:
    return cases.block(incident_id, action_id, reviewer, body.reason)


@router.post("/recovery", response_model=ProposedAction)
def check_recovery(
    incident_id: str,
    action_id: str,
    background_tasks: BackgroundTasks,
    reviewer: str = Depends(require_reviewer),
    cases: CaseService = Depends(get_cases),
) -> ProposedAction:
    """Records fresh simulator readings after an approved action. It does not clear the alert."""
    checked = cases.check_recovery(incident_id, action_id, reviewer)
    background_tasks.add_task(cases.refresh_impact, incident_id)
    return checked
