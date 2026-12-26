"""Tries a command on a copy of the simulated cluster, to see its effect before it is real."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, List, Tuple

from .model import Cluster
from .telemetry import prometheus_range

Points = List[List[Any]]  # [time, value] pairs, as Prometheus returns them


def _ahead(cluster: Cluster, argv: List[str], queries: List[str], seconds: int, step: int) -> Tuple[int, str, List[Points]]:
    now = cluster.clock()
    copy = deepcopy(cluster)
    copy.clock = lambda: now  # the command and the first reading happen at the same moment
    code, output = copy.kubectl(argv) if argv else (0, "")
    copy.clock = lambda: now + seconds
    series = [prometheus_range(copy, query, now, now + seconds, step) for query in queries]
    return code, output, [s[0]["values"] if s else [] for s in series]


def run(cluster: Cluster, argv: List[str], queries: List[str], seconds: int, step: int) -> Dict[str, Any]:
    """The answers to the queries over the next `seconds`, with and without the command. The cluster itself is not touched."""
    code, output, with_command = _ahead(cluster, argv, queries, seconds, step)
    _, _, without_command = _ahead(cluster, [], queries, seconds, step)
    return {"exit_code": code, "output": output, "with_command": with_command, "without_command": without_command}
