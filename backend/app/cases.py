"""Incident lifecycle and action-gate rules, independent of HTTP.

Every status change of a case file happens here, so the invariants are tested
directly and every endpoint gets them the same way:

  new / diagnosed / confirmed / rejected / failed --investigate--> investigating
  diagnosed / confirmed / rejected --review--> confirmed (accept, correct) | rejected
  action: pending --dry run--> dry_run_ready --approve--> approved
          pending | dry_run_ready --block--> blocked
          no dry run or approval while its diagnosis stands rejected or corrected
"""

from __future__ import annotations

import os
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

from .action_gate import ActionRunner, simulator_url
from .remediation import CommandRejected, RemediationCommand, parse_command
from .schemas import (
    ActionLogEntry,
    AlertIn,
    AlertmanagerAlert,
    GeminiActionOut,
    Incident,
    ProposedAction,
    ReviewEntry,
    ReviewIn,
    TimelineEntry,
    is_valid_service_name,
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


class Invalid(CaseError):
    status_code = 422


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

    def list(
        self, status: Optional[str] = None, service: Optional[str] = None, severity: Optional[str] = None
    ) -> List[Incident]:
        """Newest first. Each filter that is given must match exactly."""
        wanted = {k: v for k, v in {"status": status, "service": service, "severity": severity}.items() if v is not None}
        return [i for i in self.store.list_incidents() if all(getattr(i, k) == v for k, v in wanted.items())]

    def audit(self, incident_id: str) -> List[Dict[str, Any]]:
        self.get(incident_id)  # a missing case is a 404, not an empty trail
        return self.store.list_audit(incident_id)

    # -- alerts and investigation -----------------------------------------

    def create_incident(
        self, alert: AlertIn, submitted_by: Optional[str] = None, fingerprint: Optional[str] = None
    ) -> Incident:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
        firing_time = alert.firing_time or self.now()
        inc = Incident(
            id=f"INC-{stamp}-{uuid.uuid4().hex[:6].upper()}",
            alert_name=alert.alert_name,
            service=alert.service,
            metric=alert.metric,
            threshold=alert.threshold,
            observed_value=alert.observed_value,
            firing_time=firing_time,
            status="new",
            severity=alert.severity,
            summary=alert.summary or f"{alert.service} triggered {alert.metric} ({alert.threshold})",
            submitted_by=submitted_by,
            alert_fingerprint=fingerprint,
            data_source="simulated" if simulator_url() else "cluster",
            timeline=[TimelineEntry(time=firing_time, text=f"{alert.alert_name} fires on {alert.service}")],
        )
        self.store.create_incident(inc)
        self.store.append_audit(inc.id, "alert_received", {**alert.model_dump(), "submitted_by": submitted_by})
        return inc

    def receive_alertmanager(self, alerts: List[AlertmanagerAlert]) -> List[Incident]:
        """Open one incident per firing alert. Alertmanager repeats notifications, so known alerts are skipped."""
        created: List[Incident] = []
        for a in alerts:
            service = a.labels.get("service", "")
            if a.status != "firing" or not is_valid_service_name(service):
                continue
            fingerprint = f"{a.fingerprint or a.labels.get('alertname', '')}@{a.startsAt or ''}"
            if self.store.find_by_fingerprint(fingerprint):
                continue
            alert = AlertIn(
                alert_name=(a.labels.get("alertname") or "Alert")[:200],
                service=service,
                metric=a.labels.get("metric", "unknown"),
                threshold=a.annotations.get("threshold", "see alert rule"),
                observed_value=a.annotations.get("observed_value") or a.annotations.get("value") or "threshold exceeded",
                # Alertmanager sends nanoseconds, which Python 3.9 cannot parse.
                firing_time=re.sub(r"(\.\d{6})\d+", r"\1", a.startsAt) if a.startsAt else None,
                severity=a.labels.get("severity", "critical"),
                summary=a.annotations.get("summary"),
            )
            created.append(self.create_incident(alert, fingerprint=fingerprint))
        return created

    def recover_interrupted(self) -> int:
        """Investigations run in this process, so any still marked running at startup was cut off."""
        stuck = [i for i in self.list() if i.status == "investigating"]
        for inc in stuck:
            inc.status = "failed"
            inc.error = "The backend restarted during this investigation. Run it again."
            self.store.update_incident(inc)
        return len(stuck)

    def start_investigation(self, incident_id: str) -> Incident:
        with self.store.investigation_start(incident_id) as inc:
            if inc is None:
                raise NotFound(f"Incident {incident_id} not found")
            if inc.status == "investigating":
                raise Conflict("This incident is already being investigated")
            inc.status = "investigating"
            inc.error = None
            inc.tool_log, inc.causes, inc.unknowns = [], [], []
            inc.proposed_action = None
            inc.corrected_cause = None
            inc.adversarial_check = None
            inc.inconclusive = False
            inc.timeline = [entry for entry in inc.timeline if entry.source != "gemini"]
            inc.metrics = None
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
        word = {"accept": "accepted", "correct": "corrected", "reject": "rejected"}[review.decision]
        detail = f": {entry.corrected_cause.service} {entry.corrected_cause.cause_type}" if entry.corrected_cause else ""
        inc.timeline.append(TimelineEntry(time=entry.timestamp, text=f"Diagnosis {word} by {reviewer}{detail}"))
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

    def _refuse_if_overruled(self, inc: Incident) -> None:
        """An action fixes the cause Gemini named. If a reviewer said that cause is wrong, so is the action."""
        if inc.status == "rejected":
            verdict = "rejected"
        elif inc.corrected_cause:
            verdict = f"corrected to {inc.corrected_cause.service} ({inc.corrected_cause.cause_type})"
        else:
            return
        raise Conflict(f"The diagnosis behind this action was {verdict}. Accept the diagnosis or rerun the investigation first")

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
        self._refuse_if_overruled(inc)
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
        self._refuse_if_overruled(inc)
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
        ran_on = "Executed on the simulated cluster" if inc.data_source == "simulated" else "Executed with the scoped remediation account"
        self._log(inc, "approved", actor, ran_on)
        inc.timeline.append(TimelineEntry(time=self.now(), text=f"Action approved by {actor} and run: {action.command}"))
        self.store.update_incident(inc)
        self.store.append_audit(incident_id, "action_approved", {"actor": actor, "action": inc.proposed_action.model_dump()})
        return inc.proposed_action

    def check_recovery(self, incident_id: str, action_id: str, actor: str) -> ProposedAction:
        from .recovery import observe
        inc, action = self._action(incident_id, action_id)
        base = simulator_url()
        if not base or inc.data_source != "simulated" or action.status != "approved" or not action.executed_at:
            raise Conflict("An executed simulator action is required.")
        try:
            check = observe(base, inc, datetime.fromisoformat(action.executed_at), datetime.fromisoformat(self.now()))
        except ValueError as exc:
            raise Conflict(str(exc)) from exc
        if not self.store.save_recovery(inc, actor, check):
            raise Conflict("The action changed. Reload before checking again.")
        return action.model_copy(update={"recovery": check})

    def block(self, incident_id: str, action_id: str, actor: str, reason: str) -> ProposedAction:
        inc, action = self._action(incident_id, action_id)
        if action.status in ("approved", "blocked"):
            raise Conflict(f"Action is already {action.status}")
        reason = (reason or "").strip()
        if not reason:
            raise CaseError("Say why you are blocking this action")
        inc.proposed_action = action.model_copy(update={"status": "blocked", "block_reason": reason, "blocked_by": actor})
        self._log(inc, "blocked", actor, reason)
        inc.timeline.append(TimelineEntry(time=self.now(), text=f"Action blocked by {actor}: {reason}"))
        self.store.update_incident(inc)
        self.store.append_audit(incident_id, "action_blocked", {"actor": actor, "reason": reason})
        return inc.proposed_action
