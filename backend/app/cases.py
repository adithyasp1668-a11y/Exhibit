"""Incident lifecycle and action-gate rules, independent of HTTP.

Every status change of a case file happens here, so the invariants are tested
directly and every endpoint gets them the same way:

  new / diagnosed / confirmed / rejected / failed --investigate--> investigating
  diagnosed / confirmed / rejected --review--> confirmed (accept, correct) | rejected
  action: pending --dry run--> dry_run_ready --approve--> approved
          pending | dry_run_ready --block--> blocked
          pending | dry_run_ready --trial run--> unchanged, with a prediction
          none | pending | dry_run_ready --choose a compared fix--> another action, pending
          no trial run, comparison, dry run or approval while its diagnosis stands rejected or corrected
          approving after a failed trial run needs a reason
          an automatic fix needs no accepted diagnosis, but every limit in autopilot_policy.py instead
          one approved command at a time across incidents linked to the same cause, see linking.py
          back to pending if the outcome of an approved command is unknown,
          then approved if a reviewer records that it ran
          approved: Exhibit checks the service for a few minutes, see watch.py

Trial runs, comparisons, dry runs, approved commands and recovery checks are transactions:
recorded as running before they start and closed with their outcome. Only one
can run on an incident at a time.
"""

from __future__ import annotations

import logging
import os
import re
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple, Type, TypeVar

from . import autopilot_policy, comparison, impact, incomplete, linking, order_incidents, recovery, simulation, watch
from .action_gate import ActionRunner, OutcomeUnknown, simulator_url
from .remediation import CommandRejected, RemediationCommand, parse_command
from .schemas import (
    ActionLogEntry,
    AlertIn,
    AlertmanagerAlert,
    Automation,
    FixComparison,
    GeminiActionOut,
    Impact,
    Incident,
    IncompleteTransaction,
    ProposedAction,
    RecoveryConfirmation,
    RecoveryWatch,
    ReviewEntry,
    ReviewIn,
    SettleIn,
    TimelineEntry,
    Transaction,
    TransactionKind,
    is_valid_service_name,
)
from .store import CaseStore, Unit
from .tools.k8s import memory_limit_mib
from .tools.prometheus import MetricsUnavailable

log = logging.getLogger("exhibit")

T = TypeVar("T")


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


class Unavailable(CaseError):
    """Something this step needs did not answer."""

    status_code = 503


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

    def view(self, incident_id: str) -> Incident:
        """One case as it is shown. Use get() to work on it."""
        return order_incidents.show(self.store, [self.get(incident_id)])[0]

    def list(
        self, status: Optional[str] = None, service: Optional[str] = None, severity: Optional[str] = None
    ) -> List[Incident]:
        """Newest first, as they are shown. Each filter that is given must match exactly."""
        wanted = {k: v for k, v in {"status": status, "service": service, "severity": severity}.items() if v is not None}
        shown = order_incidents.show(self.store, self.store.list_incidents())
        return [i for i in shown if all(getattr(i, k) == v for k, v in wanted.items())]

    def audit(self, incident_id: str) -> List[Dict[str, Any]]:
        self.get(incident_id)  # a missing case is a 404, not an empty trail
        return self.store.list_audit(incident_id)

    def transaction(self, transaction_id: int) -> Transaction:
        found = self.store.get_transaction(transaction_id)
        if not found:
            raise NotFound(f"Transaction {transaction_id} not found")
        return found

    def transactions(self, incident_id: str) -> List[Transaction]:
        """Every step Exhibit took on this case, oldest first like the audit trail."""
        self.get(incident_id)
        return self.store.list_transactions(incident_id=incident_id)[0][::-1]

    def incomplete_transactions(self, incident_id: Optional[str] = None) -> List[IncompleteTransaction]:
        """Steps that need attention, for one case or for all of them."""
        if incident_id is not None:
            self.get(incident_id)
        return incomplete.find(self.store, datetime.fromisoformat(self.now()), incident_id)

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
        with self.store.unit() as unit:
            unit.add_incident(inc)
            unit.audit(inc.id, "alert_received", {**alert.model_dump(), "submitted_by": submitted_by})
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
        for inc in self.list():
            if inc.code_fix and inc.code_fix.status == "opening":
                note = f"The backend restarted while the pull request was opened. Look for the branch {inc.code_fix.branch} on GitHub."
                inc.code_fix = inc.code_fix.model_copy(update={"status": "failed", "note": note})
                self.store.update_incident(inc)
        return len(stuck)

    def start_investigation(self, incident_id: str, automatic: bool = False) -> Incident:
        self._close_stuck(incident_id)
        with self.store.unit() as unit:
            inc = self._load(unit, incident_id)
            if inc.status == "investigating":
                raise Conflict("This incident is already being investigated")
            if automatic and inc.status != "new":
                raise Conflict("Somebody has already started on this incident")
            self._refuse_if_running(unit, incident_id)
            fix = inc.code_fix
            if fix and fix.status == "opening":
                raise Conflict("The pull request of an approved code fix is being opened. Wait for it to finish")
            if fix and fix.status == "checked":  # it was written for the cause that is now looked at again
                inc.code_fix = fix.model_copy(update={"status": "closed", "note": "A new investigation started. Run a new dry run."})
                unit.audit(incident_id, "code_fix_closed", {"fix_id": fix.id})
            linking.keep(self.store, unit, inc)
            inc.status = "investigating"
            inc.error = None
            inc.tool_log, inc.causes, inc.unknowns = [], [], []
            inc.proposed_action = None
            inc.initial_suggestion = None
            inc.source_review = None
            inc.fix_comparison = None
            inc.corrected_cause = None
            inc.adversarial_check = None
            inc.inconclusive = False
            inc.timeline = [entry for entry in inc.timeline if entry.source == "system"]
            inc.metrics = None
            inc.automation = None  # a person who starts again continues alone
            if automatic:
                inc.automation = Automation(status="working", step="Investigating", started_at=self.now())
                inc.timeline.append(TimelineEntry(time=self.now(), text="Exhibit started to work on this by itself"))
            unit.save_incident(inc)
            unit.audit(incident_id, "investigation_started", {})
            if automatic:
                unit.audit(incident_id, "automation_started", {"actor": autopilot_policy.ACTOR})
        return inc

    # -- automatic fixes ------------------------------------------------------

    def update_automation(self, incident_id: str, **update: Any) -> Incident:
        """Note how far Exhibit got by itself. Does nothing once a person has started again."""
        with self.store.unit() as unit:
            inc = self._load(unit, incident_id)
            if inc.automation:
                inc.automation = inc.automation.model_copy(update=update)
                unit.save_incident(inc)
        return inc

    def hand_over(self, incident_id: str, reason: str) -> None:
        self._close_automation(incident_id, "handed_over", "A person has to continue", reason, f"Exhibit handed this to a person: {reason}")

    def finish_automation(self, incident_id: str, summary: str) -> None:
        self._close_automation(incident_id, "fixed", "Fixed", summary, "Exhibit fixed this incident by itself")

    def _close_automation(self, incident_id: str, status: str, step: str, reason: str, note: str) -> None:
        with self.store.unit() as unit:
            inc = self._load(unit, incident_id)
            if not inc.automation or inc.automation.finished_at:
                return
            inc.automation = inc.automation.model_copy(update={"status": status, "step": step, "reason": reason, "finished_at": self.now()})
            inc.timeline.append(TimelineEntry(time=self.now(), text=note))
            unit.save_incident(inc)
            unit.audit(incident_id, f"automation_{status}", {"actor": autopilot_policy.ACTOR, "reason": reason})

    def _refuse_unless_safe(self, inc: Incident) -> None:
        """The limits stand in for a reviewer. They are checked again here, because things may have changed since."""
        if not autopilot_policy.running(self.store):
            raise Conflict("Automatic fixes were stopped.")
        if not inc.automation or inc.automation.status != "working":
            raise Conflict("Exhibit is not working on this incident by itself.")
        checks = [*autopilot_policy.judge(self.store, inc, self.namespace, datetime.fromisoformat(self.now())), autopilot_policy.trial(inc)]
        problem = autopilot_policy.failed(checks)
        if problem:
            raise Conflict(problem)

    # -- business impact ----------------------------------------------------

    def measure_impact(self, incident_id: str, actor: Optional[str] = None) -> Impact:
        """Count the requests that failed so far and save the result on the case. Without an actor, Exhibit did it itself."""
        inc = self.get(incident_id)
        self._refuse_if_investigating(inc)
        try:
            found = impact.measure(inc, datetime.fromisoformat(self.now()))
        except MetricsUnavailable as exc:
            raise Unavailable(f"The failed requests cannot be counted: {exc}") from exc
        except ValueError as exc:
            raise CaseError(f"The failed requests cannot be counted: {exc}") from exc

        with self.store.unit() as unit:
            inc = self._load(unit, incident_id)
            self._refuse_if_investigating(inc)
            self._refuse_if_forgotten(inc.impact, found)
            inc.impact = found
            unit.save_incident(inc)
            unit.audit(incident_id, "impact_measured", {**({"actor": actor} if actor else {}), **found.model_dump()})
        return found

    def refresh_impact(self, incident_id: str) -> None:
        """Measure again in the background. A failure here must not affect the step before it."""
        try:
            self.measure_impact(incident_id)
        except CaseError as exc:
            log.warning("Impact of %s not measured: %s", incident_id, exc)

    def _refuse_if_investigating(self, inc: Incident) -> None:
        if inc.status == "investigating":  # the investigation saves the whole case when it ends
            raise Conflict("Wait for the investigation to finish")

    def _refuse_if_forgotten(self, saved: Optional[Impact], found: Impact) -> None:
        """Failed requests cannot un-fail, so a lower count means the metrics have been deleted or reset."""
        counts = {s.service: s.failed_requests or 0 for s in found.services}
        for s in saved.services if saved else []:
            # The newest readings can still settle by a few requests.
            if counts.get(s.service, 0) < 0.9 * (s.failed_requests or 0):
                raise Conflict("The metrics no longer cover this whole incident, so the saved measurement was kept")

    # -- human review -----------------------------------------------------

    def record_review(self, incident_id: str, review: ReviewIn, reviewer: str) -> Incident:
        with self.store.unit() as unit:
            inc = self._load(unit, incident_id)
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
            linking.keep(self.store, unit, inc)
            inc.reviews.insert(0, entry)
            inc.status = "rejected" if review.decision == "reject" else "confirmed"
            inc.corrected_cause = entry.corrected_cause
            word = {"accept": "accepted", "correct": "corrected", "reject": "rejected"}[review.decision]
            detail = f": {entry.corrected_cause.service} {entry.corrected_cause.cause_type}" if entry.corrected_cause else ""
            inc.timeline.append(TimelineEntry(time=entry.timestamp, text=f"Diagnosis {word} by {reviewer}{detail}"))
            unit.save_incident(inc)
            unit.audit(incident_id, "human_review", entry.model_dump())
        return inc

    # -- action gate --------------------------------------------------------

    def _load(self, unit: Unit, incident_id: str) -> Incident:
        inc = unit.get_incident(incident_id)
        if not inc:
            raise NotFound(f"Incident {incident_id} not found")
        return inc

    def _action(self, unit: Unit, incident_id: str, action_id: str) -> Tuple[Incident, ProposedAction]:
        inc = self._load(unit, incident_id)
        action = inc.proposed_action
        if not action or action.id != action_id:
            raise NotFound(f"Action {action_id} not found on {incident_id}")
        return inc, action

    def _refuse_if_running(self, unit: Unit, incident_id: str) -> None:
        for tx in unit.running_transactions(incident_id):
            step = {
                "simulation": "A trial run",
                "comparison": "A comparison of fixes",
                "dry_run": "A dry run",
                "execute": "The approved command",
                "recovery_check": "A recovery check",
            }[tx.kind]
            raise Conflict(f"{step} started by {tx.actor} is still running. Wait for it to finish")

    def _refuse_if_overruled(self, inc: Incident) -> None:
        """An action fixes the cause Gemini named. If a reviewer said that cause is wrong, so is the action."""
        if inc.status == "rejected":
            verdict = "rejected"
        elif inc.corrected_cause:
            verdict = f"corrected to {inc.corrected_cause.service} ({inc.corrected_cause.cause_type})"
        else:
            return
        raise Conflict(f"The diagnosis behind this action was {verdict}. Accept the diagnosis or rerun the investigation first")

    def _refuse_unless_accepted(self, inc: Incident) -> None:
        """A dry run changes nothing, so it can come first. A rerun starts over: its new diagnosis needs its own review."""
        if inc.status != "confirmed":
            raise Conflict("Nobody has accepted the diagnosis behind this action yet. Accept it before approving the action")

    def _command(self, action: ProposedAction) -> RemediationCommand:
        if not action.command:
            raise Conflict("This action has no command to run")
        try:
            # Re-parse every time: what runs is rebuilt from validated fields, not the stored text.
            return parse_command(action.command, self.namespace)
        except CommandRejected as exc:
            raise Forbidden(str(exc)) from exc

    @contextmanager
    def _keep_refusals(self, incident_id: str, action_id: str, actor: str, step: str) -> Iterator[None]:
        """An attempt that Exhibit stops belongs in the audit trail too. Its own changes are undone before this row is added."""
        try:
            yield
        except NotFound:
            raise
        except CaseError as refusal:
            given = {"actor": actor, "action_id": action_id, "step": step, "error": str(refusal)}
            self.store.append_audit(incident_id, "action_refused", given)
            raise

    def _log(self, inc: Incident, event: str, actor: str, note: Optional[str] = None) -> None:
        inc.action_log.append(ActionLogEntry(event=event, actor=actor, timestamp=self.now(), note=note))

    # -- transactions -------------------------------------------------------

    def _open(self, unit: Unit, inc: Incident, action: ProposedAction, kind: TransactionKind, actor: str) -> Transaction:
        self._refuse_if_running(unit, inc.id)
        return unit.start_transaction(inc.id, action.id, kind, actor, action.command)

    def _attempt(self, tx: Transaction, work: Callable[[], T], known: Type[Exception]) -> Tuple[Optional[T], Optional[Exception]]:
        """Run a step without holding the database. Returns its result, or the failure it explained itself."""
        try:
            return work(), None
        except known as exc:
            return None, exc
        except BaseException as exc:
            with self.store.unit() as unit:
                self._interrupt(unit, tx, f"Exhibit stopped during this step: {type(exc).__name__}")
            raise

    def _interrupt(self, unit: Unit, tx: Transaction, reason: str) -> None:
        """Close a transaction whose outcome is unknown."""
        unit.finish_transaction(tx.id, "interrupted", reason)
        about = {"actor": tx.actor, "action_id": tx.action_id, "transaction_id": tx.id, "kind": tx.kind, "command": tx.command}
        unit.audit(tx.incident_id, "action_interrupted", {**about, "error": reason})
        inc = unit.get_incident(tx.incident_id)
        action = inc.proposed_action if inc else None
        if tx.kind != "execute" or not action or action.id != tx.action_id:
            return
        # The command may have run, and running `rollout undo` twice restores the bad revision. Start the gate over.
        # An earlier prediction started from a cluster on which the command had not run.
        inc.proposed_action = action.model_copy(update={"status": "pending", "simulation": None})
        inc.fix_comparison = None
        note = f"Outcome unknown: {reason}. Check the cluster before running this again"
        self._log(inc, "failed", tx.actor, note)
        inc.timeline.append(TimelineEntry(time=self.now(), text=f"Action approved by {tx.actor} may have run. {note}"))
        unit.save_incident(inc)

    def close_interrupted_transactions(self) -> int:
        """Steps run in this process, so any still marked running at startup was cut off."""
        with self.store.unit() as unit:
            cut_off = unit.running_transactions()
            for tx in cut_off:
                self._interrupt(unit, tx, "The backend stopped before this step finished")
        return len(cut_off)

    def _close_stuck(self, incident_id: str) -> None:
        """Free a case whose last step never saved its result. Committed on its own, so a refusal afterwards cannot undo it."""
        now = datetime.fromisoformat(self.now())
        with self.store.unit() as unit:
            for tx in unit.running_transactions(incident_id):
                if incomplete.is_stuck(tx, now):
                    self._interrupt(unit, tx, "The result of this step was never saved")

    # -- steps ----------------------------------------------------------------

    def simulate(self, incident_id: str, action_id: str, actor: str) -> ProposedAction:
        """Run the command on a copy of the simulated cluster and save what it did there. Approval does not depend on it."""
        self._close_stuck(incident_id)
        base = simulator_url()
        with self.store.unit() as unit:
            inc, action = self._action(unit, incident_id, action_id)
            if action.status not in ("pending", "dry_run_ready"):
                raise Conflict(f"Action is {action.status}; only a pending action can be simulated")
            if not base or inc.data_source != "simulated":
                raise Conflict("A trial run needs the cluster simulator. A real cluster cannot be copied")
            self._refuse_if_overruled(inc)
            cmd = self._command(action)
            reason = simulation.why_not(inc, cmd)
            if reason:
                raise Conflict(reason)
            tx = self._open(unit, inc, action, "simulation", actor)

        now = datetime.fromisoformat(self.now())
        found, failure = self._attempt(tx, lambda: simulation.predict(base, inc, cmd, actor, now), simulation.TrialFailed)

        with self.store.unit() as unit:
            if failure:
                unit.finish_transaction(tx.id, "failed", str(failure))
            else:
                inc, action = self._action(unit, incident_id, action_id)
                inc.proposed_action = action.model_copy(update={"simulation": found})
                unit.save_incident(inc)
                unit.audit(
                    incident_id,
                    "action_simulated",
                    {"action_id": action.id, "actor": actor, "transaction_id": tx.id, "simulation": found.model_dump()},
                )
                unit.finish_transaction(tx.id, "succeeded", found.summary)
        if isinstance(failure, simulation.SimulatorDown):
            raise Unavailable(str(failure)) from failure
        if isinstance(failure, simulation.OtherFaultRunning):
            raise Conflict(str(failure)) from failure
        if failure:
            raise CaseError(f"Trial run failed:\n{failure}") from failure
        return inc.proposed_action

    def _undecided(self, inc: Incident) -> Optional[ProposedAction]:
        """The action on the case, if there is one. Refuses once it has run or was blocked: then only a rerun starts over."""
        action = inc.proposed_action
        if action and action.status in ("approved", "blocked"):
            raise Conflict(f"Action is {action.status}. Rerun the investigation to look for another fix")
        return action

    def compare_fixes(self, incident_id: str, actor: str) -> FixComparison:
        """Try the fixes that fit the diagnosis on copies of the simulated cluster, and save them ranked. Nothing is chosen or run."""
        self._close_stuck(incident_id)
        base = simulator_url()
        with self.store.unit() as unit:
            inc = self._load(unit, incident_id)
            if inc.status not in REVIEWABLE or not inc.causes:
                raise Conflict("There is no diagnosis to compare fixes for yet")
            if not base or inc.data_source != "simulated":
                raise Conflict("Comparing fixes needs the cluster simulator. A real cluster cannot be copied")
            self._refuse_if_overruled(inc)
            action = self._undecided(inc)
            proposed = self._command(action) if action and action.command else None
            reason = simulation.why_not(inc)
            if reason:
                raise Conflict(reason)
            self._refuse_if_running(unit, incident_id)
            # No single command: the audit entry lists every one that was tried.
            tx = unit.start_transaction(incident_id, action.id if action else f"ACT-{incident_id}", "comparison", actor, None)

        now = datetime.fromisoformat(self.now())
        found, failure = self._attempt(
            tx,
            lambda: comparison.compare(base, inc, proposed, self.namespace, memory_limit_mib, actor, now),
            simulation.TrialFailed,
        )

        with self.store.unit() as unit:
            if failure:
                unit.finish_transaction(tx.id, "failed", str(failure))
            else:
                inc = self._load(unit, incident_id)
                inc.fix_comparison = found
                tried = next((o.simulation for o in found.options if o.proposed), None)
                if inc.proposed_action and tried:
                    # The proposed fix has just had a trial run, so approving it follows this result.
                    inc.proposed_action = inc.proposed_action.model_copy(update={"simulation": tried})
                unit.save_incident(inc)
                unit.audit(incident_id, "fixes_compared", {"actor": actor, "transaction_id": tx.id, "comparison": found.model_dump()})
                unit.finish_transaction(tx.id, "succeeded", found.summary)
        if isinstance(failure, simulation.SimulatorDown):
            raise Unavailable(str(failure)) from failure
        if isinstance(failure, simulation.OtherFaultRunning):
            raise Conflict(str(failure)) from failure
        if failure:
            raise CaseError(f"The fixes could not be tried:\n{failure}") from failure
        return found

    def choose_fix(self, incident_id: str, command: str, actor: str) -> ProposedAction:
        """Make a compared fix the case's action. It starts at the beginning of the gate, with the trial run it already had."""
        self._close_stuck(incident_id)
        with self.store.unit() as unit:
            inc = self._load(unit, incident_id)
            self._refuse_if_investigating(inc)
            self._refuse_if_running(unit, incident_id)
            self._refuse_if_overruled(inc)
            old = self._undecided(inc)
            option = next((o for o in (inc.fix_comparison.options if inc.fix_comparison else []) if o.command == command), None)
            if not option:
                raise Conflict("Only a fix from the newest comparison can be chosen. Compare the fixes first")
            if not option.simulation:
                raise Conflict("This fix does not work on a copy of the cluster, so it cannot be chosen")
            if old and old.command == option.command:
                return old  # keeps its dry run
            # A new ID: someone who still sees the old action must not dry run or approve this one by mistake.
            chosen = ProposedAction(
                id=f"ACT-{incident_id}-{uuid.uuid4().hex[:6].upper()}", description=f"{option.title}.", command=option.command,
                status="pending", simulation=option.simulation, chosen_by=actor,
            )
            self._command(chosen)
            inc.proposed_action = chosen
            instead = f" instead of: {old.command}" if old and old.command else ""
            inc.timeline.append(TimelineEntry(time=self.now(), text=f"{actor} chose another fix: {option.command}{instead}"))
            unit.save_incident(inc)
            unit.audit(
                incident_id,
                "fix_chosen",
                {"actor": actor, "action": chosen.model_dump(), "replaced": old.model_dump() if old else None},
            )
        return chosen

    def dry_run(self, incident_id: str, action_id: str, actor: str, automatic: bool = False) -> ProposedAction:
        self._close_stuck(incident_id)
        with self.store.unit() as unit:
            inc, action = self._action(unit, incident_id, action_id)
            if action.status not in ("pending", "dry_run_ready"):
                raise Conflict(f"Action is {action.status}; only a pending action can be dry run")
            self._refuse_if_overruled(inc)
            if automatic:
                self._refuse_unless_safe(inc)
            elif inc.review_before_dry_run and inc.status != "confirmed":
                raise Conflict("Review and accept the diagnosis before running the safety check")
            cmd = self._command(action)
            tx = self._open(unit, inc, action, "dry_run", actor)

        output, failure = self._attempt(tx, lambda: self.runner.dry_run(cmd), RuntimeError)

        with self.store.unit() as unit:
            inc, action = self._action(unit, incident_id, action_id)
            if failure:
                self._log(inc, "failed", actor, f"Dry run failed: {failure}")
                inc.proposed_action = action.model_copy(
                    update={"status": "pending", "dry_run_output": str(failure), "dry_run_by": actor}
                )
                unit.audit(incident_id, "action_dry_run_failed", {"actor": actor, "transaction_id": tx.id, "error": str(failure)})
                unit.finish_transaction(tx.id, "failed", str(failure))
            else:
                self._log(inc, "dry_run", actor, "Server dry run passed")
                inc.proposed_action = action.model_copy(
                    update={"status": "dry_run_ready", "dry_run_output": output, "dry_run_by": actor}
                )
                unit.audit(
                    incident_id,
                    "action_dry_run",
                    {"actor": actor, "transaction_id": tx.id, "action": inc.proposed_action.model_dump()},
                )
                unit.finish_transaction(tx.id, "succeeded", output)
            unit.save_incident(inc)
        if failure:
            raise CaseError(f"Dry run failed:\n{failure}") from failure
        return inc.proposed_action

    def approve(self, incident_id: str, action_id: str, actor: str, reason: str = "", automatic: bool = False) -> ProposedAction:
        """Run the command. No route passes `automatic`: only autopilot.py does."""
        self._close_stuck(incident_id)
        reason = reason.strip()
        with self._keep_refusals(incident_id, action_id, actor, "approve"), self.store.unit() as unit:
            inc, action = self._action(unit, incident_id, action_id)
            if action.status != "dry_run_ready":
                raise Conflict("Run a passing dry run before approving this action")
            self._refuse_if_overruled(inc)
            if inc.submitted_by and inc.submitted_by == actor:
                raise Forbidden("You submitted this alert, so another reviewer must approve its action")
            if automatic:
                self._refuse_unless_safe(inc)
            else:
                self._refuse_unless_accepted(inc)
            trial = action.simulation
            against_trial = trial is not None and trial.verdict in simulation.FAILED
            if against_trial and not reason:
                raise CaseError(f"{trial.summary} Say why you are approving it anyway")
            cmd = self._command(action)
            blocker = linking.blocker(self.store, unit, inc, action.command)
            if blocker:
                raise Conflict(blocker)
            linking.keep(self.store, unit, inc, running=True)
            tx = self._open(unit, inc, action, "execute", actor)
            # Saved before the command starts, so that nothing that happens to it can lose who approved it and why.
            approval = {"actor": actor, "action_id": action_id, "transaction_id": tx.id, "command": action.command, "reason": reason}
            unit.audit(incident_id, "approval_given", approval)
            if reason:
                given = {"actor": actor, "transaction_id": tx.id, "reason": reason, "trial_run": trial.verdict if trial else None}
                unit.audit(incident_id, "approval_reason", given)

        output, failure = self._attempt(tx, lambda: self.runner.execute(cmd), RuntimeError)

        with self.store.unit() as unit:
            if isinstance(failure, OutcomeUnknown):
                self._interrupt(unit, tx, str(failure))
            else:
                inc, action = self._action(unit, incident_id, action_id)
                if failure:
                    self._log(inc, "failed", actor, f"Execution failed: {failure}")
                    given = {"actor": actor, "action_id": action_id, "transaction_id": tx.id, "command": action.command, "error": str(failure)}
                    unit.audit(incident_id, "action_failed", given)
                    unit.finish_transaction(tx.id, "failed", str(failure))
                else:
                    inc.proposed_action = action.model_copy(
                        update={
                            "status": "approved",
                            "approved_by": actor,
                            "approval_reason": reason or None,
                            "executed_at": self.now(),
                            "execution_output": output,
                            "recovery_watch": self._begin_watch(inc),
                        }
                    )
                    simulated = inc.data_source == "simulated"
                    ran_on = "Executed on the simulated cluster" if simulated else "Executed with the scoped remediation account"
                    why = f". Approved although its trial run failed: {reason}" if against_trial else f". Reason: {reason}" if reason else ""
                    self._log(inc, "approved", actor, ran_on + why)
                    inc.timeline.append(TimelineEntry(time=self.now(), text=f"Action approved by {actor} and run: {action.command}{why}"))
                    unit.audit(
                        incident_id,
                        "action_approved",
                        {"actor": actor, "transaction_id": tx.id, "action": inc.proposed_action.model_dump()},
                    )
                    unit.finish_transaction(tx.id, "succeeded", output)
                unit.save_incident(inc)
        if isinstance(failure, OutcomeUnknown):
            raise CaseError(f"The command may have run. Check the cluster before trying again:\n{failure}") from failure
        if failure:
            raise CaseError(f"The command failed:\n{failure}") from failure
        return inc.proposed_action

    def _begin_watch(self, inc: Incident) -> Optional[RecoveryWatch]:
        limit = recovery.measurable(inc)
        return watch.begin(inc.service, limit, datetime.fromisoformat(self.now())) if limit else None

    def watch_recoveries(self) -> None:
        """Take the next reading for every fix that is being watched. watch.run calls this every few seconds."""
        for incident_id in self.store.watched_incidents():
            try:
                self._watch(incident_id)
            except Exception:  # one broken case must not stop the checks of the others
                log.exception("Recovery check of %s skipped", incident_id)

    def _watch(self, incident_id: str) -> None:
        base, now = simulator_url(), datetime.fromisoformat(self.now())
        inc = self.get(incident_id)
        action = inc.proposed_action
        if not action or not action.recovery_watch or not action.executed_at:
            return
        check, current = None, True
        try:
            if base:
                check = recovery.observe(base, inc, datetime.fromisoformat(action.executed_at), now)
                # Asked after the reading, so a reading from after the exercise ended is never used.
                current = recovery.still_current(base, inc)
        except ValueError as exc:
            log.info("No recovery reading for %s: %s", incident_id, exc)
            check = None

        with self.store.unit() as unit:
            inc = self._load(unit, incident_id)
            before = inc.proposed_action.recovery_watch if inc.proposed_action else None
            if before != action.recovery_watch:
                return  # a rerun of the investigation replaced the action meanwhile
            after = watch.add(before, check, now) if current else watch.stop(before, now)
            update: Dict[str, Any] = {"recovery_watch": after}
            if check and current:
                update["recovery"] = check
            inc.proposed_action = inc.proposed_action.model_copy(update=update)
            finished = after.status != "watching"
            if finished:
                self._end_watch(unit, inc, after)
            unit.save_incident(inc)
            # The case must not say "still failing" beside a healthy reading.
            outdated = bool(check and current and check.below_limit and inc.impact and any(s.status == "failing" for s in inc.impact.services))
        if finished or outdated:
            self.refresh_impact(incident_id)

    def _end_watch(self, unit: Unit, inc: Incident, found: RecoveryWatch) -> None:
        """Record the whole watch as one step. It was never a running one, because that would lock the incident."""
        action = inc.proposed_action
        inc.timeline.append(TimelineEntry(time=self.now(), text=found.summary))
        tx = unit.record_transaction(
            inc.id, action.id, "recovery_check", "failed" if found.status == "unknown" else "succeeded", found.started_at,
            found.summary, watch.ACTOR, action.command,
        )
        unit.audit(
            inc.id,
            "recovery_watched",
            {"action_id": action.id, "actor": watch.ACTOR, "transaction_id": tx.id, "watch": found.model_dump()},
        )

    def check_recovery(self, incident_id: str, action_id: str, actor: str) -> ProposedAction:
        self._close_stuck(incident_id)
        base = simulator_url()
        with self.store.unit() as unit:
            inc, action = self._action(unit, incident_id, action_id)
            blocked = action.status == "blocked" and not action.executed_at
            anchor = action.executed_at if action.status == "approved" else None
            if blocked:
                anchor = next((row.timestamp for row in reversed(inc.action_log) if row.event == "blocked"), None)
            if not base or inc.data_source != "simulated" or not anchor:
                raise Conflict("An executed simulator action is required.")
            if blocked and datetime.fromisoformat(self.now()).timestamp() - datetime.fromisoformat(anchor).timestamp() < 12:
                raise Conflict("Wait 12 seconds after blocking for three fresh samples.")
            tx = self._open(unit, inc, action, "recovery_check", actor)

        def measure():
            if blocked and not recovery.still_current(base, inc):
                raise ValueError("This exercise has ended. Its service health cannot be verified.")
            return recovery.observe(base, inc, datetime.fromisoformat(anchor), datetime.fromisoformat(self.now()))

        check, failure = self._attempt(tx, measure, ValueError)

        with self.store.unit() as unit:
            if failure:
                given = {"actor": actor, "action_id": action_id, "transaction_id": tx.id, "error": str(failure)}
                unit.audit(incident_id, "recovery_check_failed", given)
                unit.finish_transaction(tx.id, "failed", str(failure))
            else:
                inc, action = self._action(unit, incident_id, action_id)
                inc.proposed_action = action.model_copy(update={"recovery": check})
                unit.save_incident(inc)
                unit.audit(
                    incident_id,
                    "recovery_checked",
                    {"action_id": action.id, "actor": actor, "transaction_id": tx.id, "observation": check.model_dump(),
                     **({"health_only": True} if blocked else {})},
                )
                readings = ", ".join(f"{value:g}" for value in check.values)
                side = "below" if check.below_limit else "not below"
                unit.finish_transaction(tx.id, "succeeded", f"{check.metric} {readings} {check.unit}, {side} {check.limit:g} {check.unit}")
        if failure:
            raise Conflict(str(failure)) from failure
        return inc.proposed_action

    def settle(self, transaction_id: int, settlement: SettleIn, actor: str) -> Incident:
        """Record what a reviewer found out about a command: whether it ran, or whether the service recovered."""
        incident_id = self.transaction(transaction_id).incident_id
        self._close_stuck(incident_id)
        result, note = settlement.result, settlement.note.strip()
        if not note:
            raise CaseError("Say how you know")
        with self.store.unit() as unit:
            inc = self._load(unit, incident_id)
            self._refuse_if_investigating(inc)
            self._refuse_if_running(unit, incident_id)
            last = incomplete.last_command(self.store.list_audit(incident_id))
            unknown_outcome = last is not None and last.reason == "outcome_unknown"
            # Whether the service recovered can be answered again: it may fail again, or the first answer was wrong.
            if last is None or last.transaction_id != transaction_id or (unknown_outcome and last.settled):
                raise Conflict("There is nothing to record about this step. Only an incident's latest command can be settled")
            fitting = ("ran", "did_not_run") if unknown_outcome else ("recovered", "not_recovered")
            if result not in fitting:
                raise Conflict(f"This step can only be settled with {' or '.join(fitting)}")

            tx = self.transaction(transaction_id)
            action = inc.proposed_action if last.on_case else None
            if action and result == "ran":
                # A trial run made since then started from a cluster on which the command had already run.
                inc.proposed_action = action.model_copy(
                    update={
                        "status": "approved", "approved_by": tx.actor, "executed_at": tx.started_at, "simulation": None,
                        "recovery_watch": self._begin_watch(inc),
                    }
                )
                inc.fix_comparison = None
            elif action and result in ("recovered", "not_recovered"):
                found = RecoveryConfirmation(recovered=result == "recovered", note=note, confirmed_by=actor, confirmed_at=self.now())
                inc.proposed_action = action.model_copy(update={"recovery_confirmation": found})
            text = {
                "ran": "recorded that the approved command ran",
                "did_not_run": "recorded that the approved command did not run",
                "recovered": "confirmed that the service recovered",
                "not_recovered": "recorded that the service has not recovered",
            }[result]
            inc.timeline.append(TimelineEntry(time=self.now(), text=f"{actor} {text}: {note}"))
            unit.save_incident(inc)
            settled = {"actor": actor, "action_id": tx.action_id, "transaction_id": transaction_id, "command": tx.command}
            unit.audit(incident_id, "step_settled", {**settled, "result": result, "note": note})
        return inc

    def block(self, incident_id: str, action_id: str, actor: str, reason: str) -> ProposedAction:
        self._close_stuck(incident_id)
        with self._keep_refusals(incident_id, action_id, actor, "block"), self.store.unit() as unit:
            inc, action = self._action(unit, incident_id, action_id)
            if action.status in ("approved", "blocked"):
                raise Conflict(f"Action is already {action.status}")
            self._refuse_if_running(unit, incident_id)
            reason = (reason or "").strip()
            if not reason:
                raise CaseError("Say why you are blocking this action")
            inc.proposed_action = action.model_copy(update={"status": "blocked", "block_reason": reason, "blocked_by": actor})
            self._log(inc, "blocked", actor, reason)
            inc.timeline.append(TimelineEntry(time=self.now(), text=f"Action blocked by {actor}: {reason}"))
            unit.save_incident(inc)
            unit.audit(incident_id, "action_blocked", {"actor": actor, "action_id": action_id, "command": action.command, "reason": reason})
        return inc.proposed_action
