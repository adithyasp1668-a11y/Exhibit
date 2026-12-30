"""A fix in the source code: dry run, approval by another person, pull request, and a new check after the deployment."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from ..auth import require_reviewer
from ..code_fix import CodeFixes
from .. import practice_fix
from ..schemas import BlockIn, CodeFix, CodeFixIn, CodeFixResultIn
from .errors import REVIEWER_ERRORS, errors

router = APIRouter(prefix="/api/incidents/{incident_id}/code-fix", tags=["code fixes"],
                   responses=errors(400, 403, 404, 409, *REVIEWER_ERRORS))


def fixes(request: Request) -> CodeFixes:
    return CodeFixes(request.app.state.cases)


@router.post("/practice-preview", response_model=CodeFix)
def preview_practice(incident_id: str, actor: str = Depends(require_reviewer), code: CodeFixes = Depends(fixes)):
    return practice_fix.run(code, incident_id, actor, "preview")


@router.post("/{fix_id}/practice-deploy", response_model=CodeFix)
def deploy_practice(incident_id: str, fix_id: str, actor: str = Depends(require_reviewer), code: CodeFixes = Depends(fixes)):
    return practice_fix.run(code, incident_id, actor, "deploy", fix_id)


@router.post("/{fix_id}/practice-check", response_model=CodeFix)
def check_practice(incident_id: str, fix_id: str, actor: str = Depends(require_reviewer), code: CodeFixes = Depends(fixes)):
    return practice_fix.run(code, incident_id, actor, "check", fix_id)


@router.post("/dry-run", response_model=CodeFix)
def dry_run(incident_id: str, body: CodeFixIn, reviewer: str = Depends(require_reviewer), code: CodeFixes = Depends(fixes)) -> CodeFix:
    """Tries the change on the newest version of the file. Nothing is written."""
    return code.dry_run(incident_id, body, reviewer)


@router.post("/{fix_id}/approve", response_model=CodeFix)
def approve(incident_id: str, fix_id: str, reviewer: str = Depends(require_reviewer), code: CodeFixes = Depends(fixes)) -> CodeFix:
    """Opens a pull request. Needs a reviewer who neither wrote the fix nor reported the incident. Never merges."""
    return code.approve(incident_id, fix_id, reviewer)


@router.post("/{fix_id}/block", response_model=CodeFix)
def block(incident_id: str, fix_id: str, body: BlockIn, reviewer: str = Depends(require_reviewer), code: CodeFixes = Depends(fixes)) -> CodeFix:
    return code.block(incident_id, fix_id, reviewer, body.reason)


@router.post("/{fix_id}/check", response_model=CodeFix)
def check(incident_id: str, fix_id: str, reviewer: str = Depends(require_reviewer), code: CodeFixes = Depends(fixes)) -> CodeFix:
    """Reads the pull request and its tests, and after the merge the code and the running service, again."""
    return code.check(incident_id, fix_id, reviewer)


@router.post("/{fix_id}/result", response_model=CodeFix)
def result(incident_id: str, fix_id: str, body: CodeFixResultIn, reviewer: str = Depends(require_reviewer),
           code: CodeFixes = Depends(fixes)) -> CodeFix:
    return code.settle(incident_id, fix_id, reviewer, body.working, body.note)
