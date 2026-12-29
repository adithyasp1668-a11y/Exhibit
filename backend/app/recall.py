"""Solving a repeated failure the way it was solved before, without asking an AI model.

A past incident is only reused when its fix was a rollback that a person accepted (or the automatic fixes finished) and
the service was then shown to recover. The new incident has to be the same alert, caused by the same rollout, seen in
its own fresh evidence.

A fix in the code is reused when a person accepted the cause and later recorded that the deployed fix works. The new
incident has to be the same alert with the same error in its logs, and its fresh code has to show the old or the new lines.

Any doubt means the AI investigates as usual. A reused fix still needs every normal approval.
"""

from __future__ import annotations

import re
from typing import Dict, FrozenSet, List, NamedTuple, Optional, Set, Tuple

from . import linking
from .remediation import CommandRejected, parse_command
from .schemas import GeminiDiagnosisOut, Incident
from .store import CaseStore
from .tools.prometheus import NO_ANOMALY, canonical_metric
from .tools.redact import redact_text


class Known(NamedTuple):
    incident: Incident
    diagnosis: GeminiDiagnosisOut


Settings = FrozenSet[Tuple[str, str, str]]


def _newest_rollout(store: CaseStore, inc: Incident, service: str) -> Tuple[Settings, Set[str]]:
    """What the latest rollout of this service changed, and the records that show it."""
    changes = {c: exhibit for c, exhibit in linking.recorded_changes(store, inc).items() if c.service == service}
    latest = max((c.revision for c in changes), default=0)
    newest = {c: exhibit for c, exhibit in changes.items() if c.revision == latest}
    return frozenset((c.setting, c.before, c.after) for c in newest), set(newest.values())


def _doubted(store: CaseStore, inc: Incident) -> bool:
    """Whether anybody ever refused the diagnosis or its fix, or it did not hold. A new investigation does not erase that."""
    if any(row.decision != "accept" for row in inc.reviews) or any(row.event == "blocked" for row in inc.action_log):
        return True
    for row in store.list_audit(inc.id):
        given = row["payload"]
        if row["event"] == "step_settled" and given.get("result") == "not_recovered":
            return True
        if row["event"] == "recovery_watched" and given.get("watch", {}).get("status") in ("came_back", "not_recovered"):
            return True
    return False


def outcome(store: CaseStore, inc: Incident) -> Optional[bool]:
    """Whether the diagnosis and its fix held. None when that was never established."""
    if _doubted(store, inc):
        return False
    if inc.status == "rejected" or inc.corrected_cause:
        return False
    action = inc.proposed_action
    if action and action.status == "blocked":
        return False
    if not action or not action.executed_at:
        return None
    # A person who looked at the service decides over the automatic readings.
    if action.recovery_confirmation:
        recovered: Optional[bool] = action.recovery_confirmation.recovered
    else:
        status = action.recovery_watch.status if action.recovery_watch else None
        recovered = {"recovered": True, "came_back": False, "not_recovered": False}.get(status or "")
    if recovered is False:
        return False
    accepted = bool(inc.reviews) or bool(inc.automation and inc.automation.status == "fixed")
    return True if recovered and accepted and not inc.inconclusive else None


def _rolled_back(inc: Incident, service: str, namespace: str) -> bool:
    try:
        command = parse_command(inc.proposed_action.command or "", namespace)  # type: ignore[union-attr]
    except CommandRejected:
        return False
    return command.verb == "rollout_undo" and command.value is None and command.deployment == service


def find(store: CaseStore, inc: Incident, unavailable: List[str], namespace: str) -> Optional[Known]:
    """The proven solution that fits the evidence already collected for this incident, or None."""
    if unavailable or _doubted(store, inc):
        return None
    fixed_in_code = _code_solution(store, inc)
    if fixed_in_code:
        return fixed_in_code
    metric = canonical_metric(inc.metric)
    symptom = next((step.exhibits[0] for step in inc.tool_log if step.tool == "get_metrics" and step.exhibits
                    and step.args.get("service") == inc.service and NO_ANOMALY not in step.summary), None)
    if not symptom or not metric:
        return None

    alike = [past for past in store.list_incidents() if past.id != inc.id
             and (past.alert_name, past.service, past.data_source) == (inc.alert_name, inc.service, inc.data_source)
             and canonical_metric(past.metric) == metric]
    # A later investigation can replace the evidence of a doubted incident, so its rollout is not compared.
    if any(_doubted(store, past) for past in alike):
        return None
    proven: Optional[Tuple[Incident, Settings, Set[str]]] = None
    for past in alike:
        if not past.causes:
            continue
        cause = past.causes[0]
        ours, records = _newest_rollout(store, inc, cause.service)
        if not ours or _newest_rollout(store, past, cause.service)[0] != ours:
            continue
        held = outcome(store, past)
        if held is None:
            continue
        if not held or not _rolled_back(past, cause.service, namespace):
            return None
        if proven is None or past.firing_time > proven[0].firing_time:
            proven = past, ours, records
    if proven is None:
        return None
    past, ours, records = proven
    return Known(past, _again(past, sorted(records), symptom, ours))


def _errors(store: CaseStore, inc: Incident) -> Dict[str, str]:
    """The kinds of error in the logs of this incident, without their numbers, and the record of each."""
    found = {}
    for step in inc.tool_log:
        if step.tool == "get_logs" and step.args.get("service") == inc.service:
            for ref in step.exhibits:
                for line in (store.get_exhibit(ref) or {}).get("lines", []):
                    if line.get("level") == "ERROR":
                        found[re.sub(r"\S*\d\S*", "#", line["message"])] = ref
    return found


def _code_solution(store: CaseStore, inc: Incident) -> Optional[Known]:
    alike = [past for past in store.list_incidents() if past.id != inc.id
             and (past.alert_name, past.service, past.data_source) == (inc.alert_name, inc.service, inc.data_source)]
    if any(_doubted(store, past) or (past.code_fix and past.code_fix.status == "not_working") for past in alike):
        return None
    proven = [past for past in alike if past.code_fix and past.code_fix.status == "working" and past.status == "confirmed"
              and past.reviews and past.causes and past.causes[0].cause_type == "code_defect"]
    if not proven:
        return None
    past = max(proven, key=lambda case: case.firing_time)
    fix, ours, before = past.code_fix, _errors(store, inc), _errors(store, past)
    symptom = next((ref for kind, ref in ours.items() if kind in before), None)
    if not symptom:
        return None
    old, new = (redact_text(text).strip() for text in (fix.before, fix.after))
    shown = [(ref, part["code"]) for step in inc.tool_log if step.tool == "get_source_code" for ref in step.exhibits
             for record in [store.get_exhibit(ref) or {}] if record.get("repository") == fix.repository
             for part in record.get("snippets", []) if part["path"] == fix.path]
    fixed = next((ref for ref, code in shown if new and new in code), None)
    broken = next((ref for ref, code in shown if old and old in code and not (new and new in code)), None)
    if fixed:
        found, state = fixed, f"The newest code of {fix.path} holds the fix of {past.id}, so the failing service may run an older version."
        todo = f"Deploy the newest version. It holds the fix that worked in {past.id}: {fix.pull_url}"
    elif broken:
        found, state = broken, f"{fix.path} holds the same faulty lines that {past.id} replaced."
        todo = f"Make the change that worked in {past.id} again: {fix.pull_url}"
    else:
        return None
    cause = past.causes[0]
    return Known(past, GeminiDiagnosisOut.model_validate({
        "causes": [{
            "rank": 1, "service": cause.service, "cause_type": cause.cause_type, "summary": cause.summary, "confidence": cause.confidence,
            "claims": [{"text": f"The logs show the same error as in {past.id}.", "exhibits": [symptom]}, {"text": state, "exhibits": [found]}],
        }],
        "unknowns": ["Which version is deployed"], "timeline": [], "proposed_action": {"description": todo, "command": None},
    }))


def _again(past: Incident, records: List[str], symptom: str, settings: Settings) -> GeminiDiagnosisOut:
    cause = past.causes[0]
    changed = ", ".join(f"{setting} from {before} to {after}" for setting, before, after in sorted(settings))
    action = past.proposed_action
    return GeminiDiagnosisOut.model_validate({
        "causes": [{
            "rank": 1, "service": cause.service, "cause_type": cause.cause_type, "summary": cause.summary, "confidence": cause.confidence,
            "claims": [
                {"text": f"The latest rollout of {cause.service} changed {changed}, exactly as in {past.id}.", "exhibits": records},
                {"text": f"{past.service} shows the same symptom as in {past.id}.", "exhibits": [symptom]},
            ],
        }, *({  # what was doubtful then is still doubtful
            "rank": other.rank, "service": other.service, "cause_type": other.cause_type, "summary": other.summary,
            "confidence": other.confidence, "claims": [],
        } for other in past.causes[1:])],
        "unknowns": list(past.unknowns), "timeline": [],
        "proposed_action": {"description": f"{action.description} This fix worked in {past.id}.", "command": action.command},  # type: ignore[union-attr]
    })
