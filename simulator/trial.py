"""Tries commands on copies of the simulated cluster, to see their effect before it is real."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, List, Tuple

from .model import Cluster
from .telemetry import prometheus_range

Points = List[List[Any]]  # [time, value] pairs, as Prometheus returns them


def _ahead(cluster: Cluster, now: float, argv: List[str], queries: List[str], seconds: int, step: int) -> Tuple[int, str, List[Points]]:
    copy = deepcopy(cluster)
    copy.clock = lambda: now  # the command and the first reading happen at the same moment
    code, output = copy.kubectl(argv) if argv else (0, "")
    copy.clock = lambda: now + seconds
    series = [prometheus_range(copy, query, now, now + seconds, step) for query in queries]
    return code, output, [s[0]["values"] if s else [] for s in series]


def run(cluster: Cluster, commands: List[List[str]], queries: List[str], seconds: int, step: int) -> Dict[str, Any]:
    """The answers to the queries over the next `seconds`, without a command and with each one. The cluster itself is not touched.

    Every command gets its own copy and starts from the same moment, so the results can be compared.
    """
    now = cluster.clock()
    _, _, without_command = _ahead(cluster, now, [], queries, seconds, step)
    trials = []
    for argv in commands:
        code, output, with_command = _ahead(cluster, now, argv, queries, seconds, step)
        trials.append({"exit_code": code, "output": output, "with_command": with_command})
    return {"without_command": without_command, "trials": trials}
