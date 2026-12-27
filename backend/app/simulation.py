"""Predicts what commands would do, by running each on its own copy of the simulated cluster.

One more copy runs ahead without a command. Every copy runs a few minutes ahead and is read
with the queries Exhibit uses everywhere else. A real cluster cannot be copied like this.
"""

from __future__ import annotations

import math
import re
from datetime import datetime
from typing import Any, Dict, List, NamedTuple, Optional, Tuple, Union

import httpx

from .impact import ALERT_LIMIT_PCT, STOREFRONT
from .recovery import AlertLimit, alert_limit
from .remediation import RemediationCommand
from .schemas import ActionSimulation, Incident, SimulatedReading
from .tools.prometheus import METRICS, canonical_metric

DURATION_S = 300  # restart alerts count over five minutes, and a memory leak needs over one minute to kill a container
STEP_S = 10
SETTLED_S = 60  # the end of the run, by which time a fix has taken effect
TIMEOUT_S = 10

FAILED = ("does_not_recover", "makes_worse")  # verdicts that a reviewer may only override with a reason

_NAMES = {"error_rate": "error rate", "p95_latency": "p95 latency", "restarts": "restart count"}


class TrialFailed(RuntimeError):
    """The command does not work on the copy either."""


class SimulatorDown(TrialFailed):
    """The simulator gave no usable answer."""


class OtherFaultRunning(TrialFailed):
    """The simulator runs one fault at a time, and the current one belongs to another incident."""


class _Watched(NamedTuple):
    service: str
    limit: AlertLimit
    without_command: List[Tuple[float, float]]
    with_command: List[Tuple[float, float]]

    def reading(self) -> SimulatedReading:
        metric, unit, limit = self.limit
        ends = (_at_end(metric, points) for points in (self.without_command, self.with_command))
        without, with_ = (round(value, 2) for value in ends)
        return SimulatedReading(service=self.service, metric=metric, unit=unit, limit=limit, without_command=without, with_command=with_)


def _at_end(metric: str, points: List[Tuple[float, float]]) -> float:
    """The worst value once things have settled. Restarts are a running total, so for them it is how many were added."""
    if metric == "restarts":
        return points[-1][1] - points[0][1]
    return max(value for at, value in points if at >= points[-1][0] - SETTLED_S)


def why_not(incident: Incident, command: Optional[RemediationCommand] = None) -> Optional[str]:
    """Why a trial run would tell nothing about this action, or about any action on this incident. None if it would."""
    if command and command.verb == "scale":
        return "The simulator does not model the number of replicas, so a trial run cannot show what scaling does"
    try:
        _limit(incident)
    except ValueError:
        return "A trial run needs an alert with an upper limit on the error rate or p95 latency, or on restarts in 5m"
    return None


def _limit(incident: Incident) -> AlertLimit:
    restarts = re.fullmatch(r">=\s*([1-9]\d{0,3})\s+in\s+5m", incident.threshold.strip())
    if restarts and canonical_metric(incident.metric) == "restarts":
        return AlertLimit("restarts", "", float(restarts[1]))
    return alert_limit(incident)


def _points(answer: Any, count: int) -> List[List[Tuple[float, float]]]:
    """The readings for each query. Raises ValueError unless every query is answered with real numbers."""
    run = [[(float(at), float(value)) for at, value in points] for points in answer]
    if len(run) != count or any(not math.isfinite(value) for points in run for _, value in points):
        raise ValueError("incomplete readings")
    return run


def _run(
    base: str, incident: Incident, commands: List[RemediationCommand], watched: Dict[Tuple[str, str], AlertLimit]
) -> List[Union[List[_Watched], TrialFailed]]:
    """What each command did on its own copy, or why it did not work there. Raises TrialFailed if no command can be tried."""
    queries = [METRICS[metric].query.format(s=service) for service, metric in watched]
    # The part before "@" is the simulator's own fingerprint. An incident reported by hand has none.
    alert = (incident.alert_fingerprint or "").partition("@")[0] or None
    request = {"commands": [c.argv() for c in commands], "queries": queries, "seconds": DURATION_S, "step": STEP_S, "alert": alert}
    try:
        response = httpx.post(f"{base}/sim/trial", json=request, timeout=TIMEOUT_S)
        if response.status_code == 409:
            raise OtherFaultRunning("The simulator now runs another incident's fault, so a trial run would show that incident's numbers")
        response.raise_for_status()
        body = response.json()
        without = _points(body["without_command"], len(queries))
        trials = [(int(t["exit_code"]), str(t["output"]), _points(t["with_command"], len(queries))) for t in body["trials"]]
        if len(trials) != len(commands):
            raise ValueError("incomplete trials")
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
        raise SimulatorDown(f"The cluster simulator did not answer: {exc}") from exc
    found: List[Union[List[_Watched], TrialFailed]] = []
    for command, (code, output, with_) in zip(commands, trials):
        if code != 0:
            found.append(TrialFailed(f"$ {command.display()}\n{output or f'kubectl exited with code {code}'}"))
            continue
        items = [_Watched(service, limit, *points) for ((service, _), limit), *points in zip(watched.items(), without, with_)]
        for item in items:
            if not item.without_command or not item.with_command:
                raise TrialFailed(f"The simulator has no {_NAMES[item.limit.metric]} for {item.service}")
        found.append(items)
    return found


def _healthy_after(watched: List[_Watched]) -> Optional[int]:
    """Seconds until every metric is below its limit and stays there."""
    if any(item.limit.metric == "restarts" for item in watched):
        return None  # restarts are counted over the whole run
    start, healthy_from = watched[0].with_command[0][0], None
    for moment in zip(*(item.with_command for item in watched)):
        if any(value >= item.limit.value for item, (_, value) in zip(watched, moment)):
            healthy_from = None
        elif healthy_from is None:
            healthy_from = moment[0][0]
    return None if healthy_from is None else round(healthy_from - start)


def _verdict(readings: List[SimulatedReading]) -> str:
    healthy_without = all(r.without_command < r.limit for r in readings)
    healthy_with = all(r.with_command < r.limit for r in readings)
    more_errors = any(
        r.metric == "error_rate" and r.with_command > r.without_command + METRICS["error_rate"].floor for r in readings
    )
    if more_errors or any(r.without_command < r.limit <= r.with_command for r in readings):
        return "makes_worse"
    if healthy_without:
        return "not_needed"
    return "recovers" if healthy_with else "does_not_recover"


def _summary(verdict: str, readings: List[SimulatedReading], after: Optional[int]) -> str:
    def name(r: SimulatedReading) -> str:
        return f"{r.service} {_NAMES[r.metric]}"

    def value(r: SimulatedReading, number: float) -> str:
        return f"{round(number, 1):g}{r.unit}"

    def changes(rows: List[SimulatedReading]) -> str:
        return "; ".join(f"{name(r)} {value(r, r.without_command)} without the command, {value(r, r.with_command)} with it" for r in rows)

    minutes = DURATION_S // 60
    if verdict == "makes_worse":
        return f"In the trial run the command made things worse: {changes([r for r in readings if r.with_command > r.without_command])}."
    if verdict == "not_needed":
        healthy = f"{name(readings[0])} was {value(readings[0], readings[0].without_command)}"
        return f"In the trial run nothing was over its limit even without the command: {healthy}."
    if verdict == "does_not_recover":
        still = "; ".join(f"{name(r)} was {value(r, r.with_command)}, limit {value(r, r.limit)}" for r in readings if r.with_command >= r.limit)
        return f"In the trial run the command did not fix this. After {minutes} minutes, {still}."
    when = f"within {after} seconds" if after is not None else f"over {minutes} minutes"
    return f"In the trial run the command fixed this {when}: {changes([r for r in readings if r.without_command >= r.limit])}."


def predict_all(
    base: str, incident: Incident, commands: List[RemediationCommand], actor: str, now: datetime
) -> List[Union[ActionSimulation, TrialFailed]]:
    """One answer per command, in the same order: a prediction, or why the command does not work.

    Raises TrialFailed if none can be tried. Call why_not first.
    """
    alert = _limit(incident)
    errors = AlertLimit("error_rate", METRICS["error_rate"].unit, ALERT_LIMIT_PCT)
    # The alert's own metric can look fine while requests fail: a call that is refused at once is not slow.
    watched = {(incident.service, alert.metric): alert}
    for service in (incident.service, STOREFRONT):
        watched.setdefault((service, "error_rate"), errors)

    def prediction(found: List[_Watched]) -> ActionSimulation:
        readings = [item.reading() for item in found]
        verdict = _verdict(readings)
        after = _healthy_after(found) if verdict == "recovers" else None
        return ActionSimulation(
            verdict=verdict, summary=_summary(verdict, readings, after), simulated_at=now.isoformat(), simulated_by=actor,
            duration_s=DURATION_S, recovers_after_s=after, readings=readings,
        )

    return [found if isinstance(found, TrialFailed) else prediction(found) for found in _run(base, incident, commands, watched)]


def predict(base: str, incident: Incident, command: RemediationCommand, actor: str, now: datetime) -> ActionSimulation:
    """Raises TrialFailed if the command or the simulator does not work. Call why_not first."""
    found = predict_all(base, incident, [command], actor, now)[0]
    if isinstance(found, TrialFailed):
        raise found
    return found
