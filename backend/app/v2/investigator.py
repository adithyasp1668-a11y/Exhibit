"""Lets Member 3's rules (member3/v2_investigation) look into an incident. EXHIBIT_V2_INVESTIGATOR=app.v2.investigator:member3

Only the local rules run. No model is named, so nothing is sent to a provider.
"""

from __future__ import annotations

import re
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from . import base
from .contract import Evidence, Finding, Job, Report

MEMBER3 = str(Path(__file__).resolve().parents[3] / "member3")
if MEMBER3 not in sys.path:
    sys.path.append(MEMBER3)

from intelligence.models import stamp  # noqa: E402
from v2_investigation import Snapshot, investigate  # noqa: E402

SOURCES = {"call_ok": "trace", "call_failed": "trace", "connection_refused": "trace", "revision_changed": "deployment",
           "dns_ok": "probe", "endpoints_ready": "probe", "auth_ok": "probe", "error_percent": "metric", "log_error": "log"}
NEWEST = 5  # of each check and result, so that a finding never cites more than a report may hold
GAPS = {
    "revision_changed": "No deployment was reported.", "dns_ok": "Nobody checked whether the name resolves.",
    "endpoints_ready": "Nobody checked whether the dependency is ready.", "auth_ok": "Nobody checked the credentials.",
    "error_percent": "No error rate was reported.", "source_mapping": "No source file is known for this service.",
    "revision_mismatch": "Some readings belong to another revision.", "other_trace": "Some readings belong to another request.",
    "stale_or_outside_window": "Some readings are older than five minutes.",
    "change_after_failure": "A deployment came after the first failure.",
    "recheck_after_deployment": "Some checks are from before the last deployment.",
    "distinguish_competing_causes": "More than one cause fits.", "resolve_conflicts": "Some readings contradict each other.",
    "direct_cause": "No reading points to a cause.", "M4_verified_port_pair": "The configured port was not compared with the intended one.",
}


async def member3(job: Job) -> Report:
    """One failed call from a service to a dependency, with every reading of that pair."""
    usable = [item for item in job.evidence
              if item.probe and not item.stale and re.fullmatch("[0-9a-f]{40}", item.deployed_sha or "")]
    failed = next((item for item in usable if item.probe.check in ("connection_refused", "call_failed")), None)
    if failed is None:
        return Report(incident_id=job.incident_id, gaps=["No source reported a fresh failed call with its trace and revision."])
    pair = dict(workspace=job.workspace, environment=job.environment, service=failed.service, dependency=failed.probe.dependency)
    groups: Dict[Any, List[Evidence]] = defaultdict(list)
    for item in usable:  # newest first
        if (item.service, item.probe.dependency) == (failed.service, failed.probe.dependency):
            groups[item.probe.check, item.probe.value if SOURCES[item.probe.check] == "probe" else None].append(item)
    names = {f"e{number}": item for number, item in enumerate(item for group in groups.values() for item in group[:NEWEST])}
    found = await investigate(Snapshot.model_validate({
        **pair, "deployed_sha": failed.deployed_sha, "incident_id": job.incident_id, "trace_id": failed.probe.trace_id,
        "as_of": stamp(base.now()),
        "observations": [{
            **pair, "deployed_sha": item.deployed_sha, "evidence_id": name, "observed_at": stamp(datetime.fromisoformat(item.observed_at)),
            "freshness": "fresh", "source": SOURCES[item.probe.check], "kind": item.probe.check,
            "trace_id": item.probe.trace_id, "value": item.probe.value} for name, item in names.items()],
    }))

    def ids(given: List[str]) -> List[str]:
        return [names[name].evidence_id for name in given]

    return Report(
        incident_id=job.incident_id,
        findings=[Finding(
            # A dependency that is not ready is itself the cause. Anything else is about how the caller reaches it.
            service=item["dependency"] if item["cause"] == "unavailable" else item["service"],
            summary=f"{item['reason']} ({item['service']} calls {item['dependency']})",
            supporting_ids=ids(item["supporting_ids"]), conflicting_ids=ids(item["conflicting_ids"]),
            uncertainty="Other readings contradict this." if item["conflicting_ids"] else "A hypothesis from these readings, not a proof.",
        ) for item in found["ranked_findings"]],
        # Receipts are not handed over, because no event names its trace. The incident shows them itself.
        gaps=[GAPS.get(gap, gap.replace("_", " ")) for gap in found["gaps"] if gap != "event"][:10],
        risk="medium" if found["risk"] == "elevated" else "unknown",
    )
