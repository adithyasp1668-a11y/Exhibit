"""Compares the fixes that fit a diagnosis: picks what is worth trying, and ranks what each did on a copy of the cluster.

Only the simulator can be copied, so this works in simulator mode only. The ranking is advice. A reviewer
chooses, and the chosen fix goes through the same dry run and approval as any other.
"""

from __future__ import annotations

from datetime import datetime
from typing import Callable, List, NamedTuple, Optional

from . import simulation
from .remediation import VERBS, RemediationCommand
from .schemas import FixComparison, FixOption, Incident

# (deployment, namespace) -> its memory limit in MiB, or None if that cannot be read
MemoryLimit = Callable[[str, str], Optional[int]]

_ORDER = ("recovers", "not_needed", "does_not_recover", "makes_worse")


class Candidates(NamedTuple):
    commands: List[RemediationCommand]
    left_out: List[str]  # fixes that are not tried, and why


def title(command: RemediationCommand) -> str:
    if command.verb == "rollout_undo":
        return f"Roll back {command.deployment} to " + (f"revision {command.value}" if command.value else "the version before")
    if command.verb == "rollout_restart":
        return f"Restart {command.deployment}"
    if command.verb == "set_memory_limit":
        return f"Set the memory limit of {command.deployment} to {command.value} MiB"
    return f"Run {command.value} copies of {command.deployment}"


def candidates(incident: Incident, proposed: Optional[RemediationCommand], namespace: str, memory_limit: MemoryLimit) -> Candidates:
    """The proposed fix first, then the usual ones for the service that the diagnosis blames."""
    service = incident.causes[0].service
    found, left_out = [], []
    if proposed:
        reason = simulation.why_not(incident, proposed)
        if reason:
            left_out.append(f"{title(proposed)}: {reason}")
        else:
            found.append(proposed)
    found += [RemediationCommand(verb, service, namespace) for verb in ("rollout_undo", "rollout_restart")]

    limit, most = memory_limit(service, namespace), VERBS["set_memory_limit"].max_value
    if limit is None:
        left_out.append(f"More memory for {service}: its memory limit could not be read")
    elif limit >= most:
        left_out.append(f"More memory for {service}: it already has {limit} MiB, and Exhibit may set {most} MiB at most")
    else:
        found.append(RemediationCommand("set_memory_limit", service, namespace, min(2 * limit, most)))
    return Candidates(list(dict.fromkeys(found)), left_out)


def _place(option: FixOption) -> tuple:
    """Sorts the best fix first. Fixes that come out the same keep the order in which they were picked, so the proposed one leads."""
    trial = option.simulation
    if trial is None:
        return (len(_ORDER), 0, 0)
    wait = trial.recovers_after_s if trial.recovers_after_s is not None else trial.duration_s
    # Whole multiples of the limit: smaller differences between two copies are noise.
    left = 0 if trial.verdict == "recovers" else max(round(r.with_command / r.limit) for r in trial.readings)
    return (_ORDER.index(trial.verdict), wait if trial.verdict == "recovers" else 0, left)


def _summary(options: List[FixOption]) -> str:
    tried = f"{len(options)} fixes" if len(options) != 1 else "1 fix"
    best = options[0].simulation
    if best and best.verdict == "recovers":
        works = sum(1 for o in options if o.simulation and o.simulation.verdict == "recovers")
        when = f", healthy within {best.recovers_after_s} seconds" if best.recovers_after_s is not None else ""
        return f"Tried {tried} on copies of the simulated cluster; {works} worked. Best: {options[0].title}{when}."
    if best and best.verdict == "not_needed":
        return f"Tried {tried} on copies of the simulated cluster. Nothing was over its limit even without a fix."
    return f"Tried {tried} on copies of the simulated cluster. None of them fixed this."


def compare(
    base: str, incident: Incident, proposed: Optional[RemediationCommand], namespace: str,
    memory_limit: MemoryLimit, actor: str, now: datetime,
) -> FixComparison:
    """Raises TrialFailed if no fix can be tried. Call simulation.why_not first."""
    commands, left_out = candidates(incident, proposed, namespace, memory_limit)
    options = []
    for command, result in zip(commands, simulation.predict_all(base, incident, commands, actor, now)):
        failed = isinstance(result, simulation.TrialFailed)
        options.append(FixOption(
            title=title(command), command=command.display(), proposed=command == proposed,
            simulation=None if failed else result, error=str(result) if failed else None,
        ))
    options.sort(key=_place)
    return FixComparison(summary=_summary(options), compared_at=now.isoformat(), compared_by=actor, options=options, left_out=left_out)
