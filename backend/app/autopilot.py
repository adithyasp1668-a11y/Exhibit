"""Takes new incidents from alert to confirmed recovery without a person, within the limits of autopilot_policy.py.

    alert -> investigation -> limits -> trial on a copy -> dry run -> fix -> five minutes of checks
                                 any doubt, failure or person stepping in -> a person takes over

It uses the same steps as a reviewer, through cases.py, so transactions, locks and the audit trail are the same.
It works on one incident at a time and never tries a second fix. It is off unless EXHIBIT_AUTOPILOT=1.
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta
from typing import Any

from . import autopilot_policy as policy
from . import watch
from .cases import CaseError, CaseService
from .orchestrator import InvestigationOrchestrator
from .schemas import AutomationCheck, Incident
from .tools.window import parse_time

log = logging.getLogger("exhibit")

EVERY_S = 3
FRESH = timedelta(minutes=10)  # an older alert waited for a person, for example while this was off
_HARMLESS = ("impact_measured", "incident_link_decided")  # what people may do without taking over


class HandOver(Exception):
    """A person has to continue. The message says why."""


class Autopilot:
    def __init__(self, cases: CaseService, orchestrator: InvestigationOrchestrator) -> None:
        self.cases, self.store, self.orchestrator = cases, cases.store, orchestrator

    def start(self) -> None:
        """At startup: turn the switch on the first time, and pick up what a restart cut off."""
        if policy.enabled() and not self.store.autopilot_switch():
            self.store.switch_autopilot(True, "Backend configuration", "EXHIBIT_AUTOPILOT=1")
        for inc in self.store.automated_incidents("working"):
            if inc.proposed_action and inc.proposed_action.status == "approved":
                self.cases.update_automation(inc.id, status="watching", step="Checking that the service recovers")
            else:
                self.cases.hand_over(inc.id, "The backend restarted while Exhibit was working on this.")

    def run(self, stopped: threading.Event) -> None:
        while not stopped.wait(EVERY_S):
            try:
                self.tick()
            except Exception:
                log.exception("Automatic fixes skipped one round")

    def tick(self) -> None:
        self.follow()
        for incident_id in self.store.new_incidents():
            if not policy.running(self.store):
                return
            if self._fresh(incident_id):
                self.handle(incident_id)
                self.follow()

    def _fresh(self, incident_id: str) -> bool:
        received = parse_time(self.store.list_audit(incident_id)[0]["timestamp"])
        since = parse_time(self.store.autopilot_switch()["changed_at"])
        return received >= since and self._now() - received < FRESH

    def _now(self) -> datetime:
        return datetime.fromisoformat(self.cases.now())

    # -- one incident -----------------------------------------------------------

    def handle(self, incident_id: str) -> None:
        try:
            self.cases.start_investigation(incident_id, automatic=True)
        except CaseError:
            return  # a person was faster
        try:
            self.orchestrator.investigate(incident_id)
            self.cases.refresh_impact(incident_id)
            self._fix(incident_id)
        except (HandOver, CaseError) as reason:
            self.cases.hand_over(incident_id, str(reason))
        except Exception:
            log.exception("Automatic fix of %s stopped", incident_id)
            self.cases.hand_over(incident_id, "Exhibit ran into an unexpected error. Check what was done before continuing.")

    def _fix(self, incident_id: str) -> None:
        inc = self._mine(incident_id, step="Checking the diagnosis")
        checks = policy.judge(self.store, inc, self.cases.namespace, self._now())
        self._require(incident_id, checks)
        action = inc.proposed_action.id

        self._mine(incident_id, step="Trying the fix on a copy")
        self.cases.simulate(incident_id, action, policy.ACTOR)
        checks.append(policy.trial(self.cases.get(incident_id)))
        self._require(incident_id, checks)

        self._mine(incident_id, step="Running the safety check")
        self.cases.dry_run(incident_id, action, policy.ACTOR, automatic=True)
        checks.append(AutomationCheck(label="Safety check", ok=True, detail="The cluster accepted the command in a dry run."))
        self._require(incident_id, checks)

        self._mine(incident_id, step="Deploying the fix")
        self.cases.approve(incident_id, action, policy.ACTOR, "Every limit for automatic fixes was met.", automatic=True)
        self.cases.update_automation(incident_id, status="watching", step="Checking that the service recovers")

    def _require(self, incident_id: str, checks: list) -> None:
        self.cases.update_automation(incident_id, checks=checks)
        problem = policy.failed(checks)
        if problem:
            raise HandOver(problem)

    def _mine(self, incident_id: str, **update: Any) -> Incident:
        """The incident, unless automatic fixes were stopped or a person stepped in."""
        if not policy.running(self.store):
            raise HandOver("Automatic fixes were stopped.")
        for row in reversed(self.store.list_audit(incident_id)):
            if row["event"] == "automation_started":
                break
            actor = row["payload"].get("actor") or row["payload"].get("reviewer")
            if row["event"] == "investigation_started" or (actor not in (None, policy.ACTOR, watch.ACTOR) and row["event"] not in _HARMLESS):
                raise HandOver(f"{actor or 'A person'} took over.")
        return self.cases.update_automation(incident_id, **update)

    # -- after the fix ------------------------------------------------------------

    def follow(self) -> None:
        """Close the incidents whose recovery checks have ended. Runs even while automatic fixes are stopped."""
        for inc in self.store.automated_incidents("watching"):
            found = inc.proposed_action.recovery_watch if inc.proposed_action else None
            if found and found.status == "recovered":
                self.cases.finish_automation(inc.id, found.summary)
            elif not found or found.status != "watching":
                self.cases.hand_over(inc.id, found.summary if found else "Nothing measures whether the service recovered.")
