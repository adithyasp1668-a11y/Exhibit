"""Incident lifecycle and action-gate rules, independent of HTTP.

Every status change of a case file happens here, so the invariants are tested
directly and every endpoint gets them the same way:

  new / diagnosed / confirmed / rejected / failed --investigate--> investigating
  diagnosed / confirmed / rejected --review--> confirmed (accept, correct) | rejected
  action: pending --dry run--> dry_run_ready --approve--> approved
          pending | dry_run_ready --block--> blocked
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from typing import Callable, List, Optional

from .action_gate import ActionRunner
from .remediation import CommandRejected, RemediationCommand, parse_command
from .schemas import (
    ActionLogEntry,
    AlertIn,
    GeminiActionOut,
    Incident,
    ProposedAction,
    ReviewEntry,
    ReviewIn,
)
from .store import CaseStore


class CaseError(Exception):
    status_code = 400


class NotFound(CaseError):
    status_code = 404


class Conflict(CaseError):
    """The case is in a state that does not allow this step."""

    status_code = 409


class Forbidden(CaseError):
    status_code = 403


REVIEWABLE = ("diagnosed", "confirmed", "rejected")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def build_proposed_action(action_id: str, proposal: Optional[GeminiActionOut], namespace: str) -> Optional[ProposedAction]:
    """Turn Gemini's proposal into an action. A command outside the allowlist is dropped, never stored as runnable."""
    if proposal is None:
        return None
    if not proposal.command:
        return ProposedAction(id=action_id, description=proposal.description, command=None, status="none")
    try:
        cmd = parse_command(proposal.command, namespace)
    except CommandRejected as exc:
        return ProposedAction(
            id=action_id,
            description=proposal.description,
            command=None,
            status="none",
            rejected_reason=f"The proposed command was refused by the action gate: {exc}",
        )
    return ProposedAction(id=action_id, description=proposal.description, command=cmd.display(), status="pending")


class CaseService:
    def __init__(
        self,
        store: CaseStore,
        runner: Optional[ActionRunner] = None,
        namespace: Optional[str] = None,
        now: Callable[[], str] = _now,
    ) -> None:
        self.store = store
        self.runner = runner or ActionRunner()
        self.namespace = namespace or os.getenv("K8S_NAMESPACE", "default")
        self.now = now

    # -- reading ----------------------------------------------------------

    def get(self, incident_id: str) -> Incident:
        inc = self.store.get_incident(incident_id)
        if not inc:
            raise NotFound(f"Incident {incident_id} not found")
        return inc

    def list(self) -> List[Incident]:
        return self.store.list_incidents()

    # -- alerts and investigation -----------------------------------------

    def create_incident(self, alert: AlertIn, submitted_by: Optional[str] = None) -> Incident:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
        inc = Incident(
            id=f"INC-{stamp}-{uuid.uuid4().hex[:6].upper()}",
            alert_name=alert.alert_name,
            service=alert.service,
            metric=alert.metric,
            threshold=alert.threshold,
            observed_value=alert.observed_value,
            firing_time=alert.firing_time or self.now(),
            status="new",
            severity=alert.severity,
            summary=alert.summary or f"{alert.service} triggered {alert.metric} ({alert.threshold})",
            submitted_by=submitted_by,
        )
        self.store.create_incident(inc)
        self.store.append_audit(inc.id, "alert_received", {**alert.model_dump(), "submitted_by": submitted_by})
        return inc

    def start_investigation(self, incident_id: str) -> Incident:
        inc = self.get(incident_id)
        if inc.status == "investigating":
            raise Conflict("This incident is already being investigated")
        inc.status = "investigating"
        inc.error = None
        self.store.update_incident(inc)
        self.store.append_audit(incident_id, "investigation_started", {})
        return inc

    # -- human review -----------------------------------------------------

    def record_review(self, incident_id: str, review: ReviewIn, reviewer: str) -> Incident:
        inc = self.get(incident_id)
        if inc.status not in REVIEWABLE or not inc.causes:
            raise Conflict("There is no diagnosis to review yet")
        reason = review.reason.strip()
        if not reason:
            raise CaseError("A reason is required for every review decision")
        if review.decision == "correct" and review.corrected_cause is None:
            raise CaseError("A correction needs the actual service, cause type and summary")

        entry = ReviewEntry(
            decision=review.decision,
            reason=reason,
            corrected_cause=review.corrected_cause if review.decision == "correct" else None,
            reviewer=reviewer,
            timestamp=self.now(),
        )
        inc.reviews.insert(0, entry)
        inc.status = "rejected" if review.decision == "reject" else "confirmed"
        inc.corrected_cause = entry.corrected_cause
        self.store.update_incident(inc)
        self.store.append_audit(incident_id, "human_review", entry.model_dump())
        return inc

    # -- action gate --------------------------------------------------------

    def _action(self, incident_id: str, action_id: str):
        inc = self.get(incident_id)
        action = inc.proposed_action
        if not action or action.id != action_id:
            raise NotFound(f"Action {action_id} not found on {incident_id}")
        return inc, action

    def _command(self, action: ProposedAction) -> RemediationCommand:
        if not action.command:
            raise Conflict("This action has no command to run")
        try:
            # Re-parse every time: what runs is rebuilt from validated fields, not the stored text.
            return parse_command(action.command, self.namespace)
        except CommandRejected as exc:
            raise Forbidden(str(exc)) from exc

    def _log(self, inc: Incident, event: str, actor: str, note: Optional[str] = None) -> None:
        inc.action_log.append(ActionLogEntry(event=event, actor=actor, timestamp=self.now(), note=note))

    def dry_run(self, incident_id: str, action_id: str, actor: str) -> ProposedAction:
        inc, action = self._action(incident_id, action_id)
        if action.status not in ("pending", "dry_run_ready"):
            raise Conflict(f"Action is {action.status}; only a pending action can be dry run")
        cmd = self._command(action)
        try:
            output = self.runner.dry_run(cmd)
        except RuntimeError as exc:
            self._log(inc, "failed", actor, f"Dry run failed: {exc}")
            inc.proposed_action = action.model_copy(update={"status": "pending", "dry_run_output": str(exc), "dry_run_by": actor})
            self.store.update_incident(inc)
            self.store.append_audit(incident_id, "action_dry_run_failed", {"actor": actor, "error": str(exc)})
            raise CaseError(f"Dry run failed:\n{exc}") from exc

        inc.proposed_action = action.model_copy(update={"status": "dry_run_ready", "dry_run_output": output, "dry_run_by": actor})
        self._log(inc, "dry_run", actor, "Server dry run passed")
        self.store.update_incident(inc)
        self.store.append_audit(incident_id, "action_dry_run", {"actor": actor, "action": inc.proposed_action.model_dump()})
        return inc.proposed_action

    def approve(self, incident_id: str, action_id: str, actor: str) -> ProposedAction:
        inc, action = self._action(incident_id, action_id)
        if action.status != "dry_run_ready":
            raise Conflict("Run a passing dry run before approving this action")
        if inc.submitted_by and inc.submitted_by == actor:
            raise Forbidden("You submitted this alert, so another reviewer must approve its action")
        cmd = self._command(action)
        try:
            output = self.runner.execute(cmd)
        except RuntimeError as exc:
            self._log(inc, "failed", actor, f"Execution failed: {exc}")
            self.store.update_incident(inc)
            self.store.append_audit(incident_id, "action_failed", {"actor": actor, "error": str(exc)})
            raise CaseError(f"The command failed:\n{exc}") from exc

        inc.proposed_action = action.model_copy(
            update={"status": "approved", "approved_by": actor, "executed_at": self.now(), "execution_output": output}
        )
        self._log(inc, "approved", actor, "Executed with the scoped remediation account")
        self.store.update_incident(inc)
        self.store.append_audit(incident_id, "action_approved", {"actor": actor, "action": inc.proposed_action.model_dump()})
        return inc.proposed_action

    def block(self, incident_id: str, action_id: str, actor: str, reason: str) -> ProposedAction:
        inc, action = self._action(incident_id, action_id)
        if action.status in ("approved", "blocked"):
            raise Conflict(f"Action is already {action.status}")
        reason = (reason or "").strip()
        if not reason:
            raise CaseError("Say why you are blocking this action")
        inc.proposed_action = action.model_copy(update={"status": "blocked", "block_reason": reason, "blocked_by": actor})
        self._log(inc, "blocked", actor, reason)
        self.store.update_incident(inc)
        self.store.append_audit(incident_id, "action_blocked", {"actor": actor, "reason": reason})
        return inc.proposed_action
