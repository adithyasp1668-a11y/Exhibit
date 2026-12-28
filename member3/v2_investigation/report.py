"""Advisory output only. This module has no executor or approval API."""

from collections import defaultdict
from types import SimpleNamespace

from intelligence.dna import verdict
from intelligence.models import dt

from .provider import review
from .source import source_map
from .types import Snapshot


async def investigate(
    snapshot: Snapshot, *, authorized_model=None, verified_port_ids=None
):
    """Host-only keywords. Never bind them to client or model input."""
    rows = []
    excluded = {}
    groups = defaultdict(list)
    for r in sorted(
        snapshot.observations, key=lambda r: (r.observed_at, r.evidence_id)
    ):
        reason = snapshot.exclusion(r)
        if reason:
            excluded[r.evidence_id] = reason
        else:
            rows.append(r)
            groups[r.kind].append(r)

    def ids(*kinds):
        return [r.evidence_id for k in kinds for r in groups[k]]

    def values(kind):
        return {r.value for r in groups[kind]}

    mapping = source_map(snapshot.service, snapshot.deployed_sha)
    failure = ids("connection_refused", "call_failed")
    success = ids("call_ok")
    gaps = [
        k
        for k in (
            "revision_changed",
            "dns_ok",
            "endpoints_ready",
            "auth_ok",
            "error_percent",
            "event",
        )
        if not groups[k]
    ]
    if not mapping:
        gaps.append("source_mapping")
    if not failure and not success:
        gaps.append("request_trace")
    gaps.extend(sorted(set(excluded.values())))
    if failure:
        first = min(r.observed_at for r in rows if r.evidence_id in failure)
        if any(r.observed_at > first for r in groups["revision_changed"]):
            gaps.append("change_after_failure")
    # Evidence from before a rollout cannot justify changing that rollout.
    changes = groups["revision_changed"]
    if changes and any(
        r.observed_at < changes[-1].observed_at
        for r in rows
        if r.source in {"probe", "config", "registry"}
    ):
        gaps.append("recheck_after_deployment")
    findings = []
    lookup = {r.evidence_id: r for r in rows}

    def order(f):
        evidence = [lookup[i] for i in f["supporting_ids"]]
        # Prefer direct, independent sources and observations nearer the trace.
        delta = min(
            abs((dt(r.observed_at) - dt(first)).total_seconds())
            for r in evidence
            if r.source != "trace"
        )
        return (
            bool(f["conflicting_ids"]),
            -len({r.source for r in evidence}),
            delta,
            f["cause"],
        )

    def add(cause, support, conflict, reason):
        if support:
            findings.append(
                {
                    "cause": cause,
                    "service": snapshot.service,
                    "dependency": snapshot.dependency,
                    "supporting_ids": support,
                    "conflicting_ids": conflict,
                    "assessment": "conflicted" if conflict else "hypothesis",
                    "reason": reason,
                }
            )

    for kind, cause, reason in (
        ("dns_ok", "dns_failure", "The target name failed a resolution check."),
        ("endpoints_ready", "unavailable", "The dependency readiness check failed."),
        ("auth_ok", "credential_error", "The credential check failed."),
    ):
        bad = []
        good = []
        for r in groups[kind]:
            if kind == "endpoints_ready":
                mark = verdict(
                    SimpleNamespace(service=r.dependency, fault_type="unavailable"),
                    SimpleNamespace(
                        service=r.dependency, query="ready", status="ok", value=r.value
                    ),
                    {},
                )
                negative = mark == "supports"
            else:
                negative = r.value == 0
            (bad if negative else good).append(r.evidence_id)
        if failure:
            add(cause, bad + failure if bad else [], good + success, reason)
    old, new = groups["deployed_port"], groups["intended_port"]
    verified = len(old) == len(new) == 1 and verified_port_ids == (
        old[0].evidence_id,
        new[0].evidence_id,
    )
    proposed = None
    if failure and not verified:
        gaps.append("M4_verified_port_pair")
    if verified and failure and old[0].value != new[0].value:
        support = ids("deployed_port", "intended_port", "connection_refused")
        competing = [
            r.evidence_id for r in rows if r.source == "probe" and r.value == 0
        ]
        add(
            "port_mismatch",
            support,
            competing + success,
            "Verified deployment and intended destination differ. Check the failed connection.",
        )
        if not groups["connection_refused"]:
            gaps.append("connection_refused")
        if (
            mapping
            and not excluded
            and not competing
            and not success
            and groups["connection_refused"]
            and all(values(k) == {1} for k in ("dns_ok", "endpoints_ready", "auth_ok"))
            and "change_after_failure" not in gaps
            and "recheck_after_deployment" not in gaps
            and groups["revision_changed"]
        ):
            proposed = {
                "kind": "review_destination_port",
                "service": snapshot.service,
                "dependency": snapshot.dependency,
                "environment": snapshot.environment,
                "base_sha": snapshot.deployed_sha,
                "old": old[0].value,
                "new": new[0].value,
                "supporting_ids": support
                + ids("dns_ok", "endpoints_ready", "auth_ok", "revision_changed"),
                "risks": ["Misrouting", "Service interruption"],
                "checks": [
                    "Confirm current revision and endpoint identity",
                    "Test exact change in isolation",
                    "Repeat failed request and compare baseline errors",
                ],
                "rollback_prerequisites": [
                    "Retain previous configuration",
                    "Check compatibility",
                    "Obtain separate rollback approval",
                ],
            }
    findings.sort(key=order)
    conflict = bool(failure and success) or any(f["conflicting_ids"] for f in findings)
    if len(findings) > 1:
        gaps.append("distinguish_competing_causes")
    if conflict:
        gaps.append("resolve_conflicts")
    if failure and not findings:
        gaps.append("direct_cause")
    receipts = [r for r in rows if r.event]
    unknown = any(r.event.status == "timed_out" for r in receipts)
    return {
        "incident_id": snapshot.incident_id,
        "scope": snapshot.model_dump(
            include={
                "workspace",
                "environment",
                "service",
                "dependency",
                "deployed_sha",
                "as_of",
                "trace_id",
            }
        ),
        "source_mapping": mapping,
        "topology": {
            "caller": snapshot.service,
            "callee": snapshot.dependency,
            "classification": "observed" if failure or success else "unconfirmed",
            "evidence_ids": failure + success,
        },
        "observations": [
            r.model_dump(
                mode="json",
                exclude={
                    "workspace",
                    "environment",
                    "service",
                    "dependency",
                    "deployed_sha",
                },
                exclude_none=True,
            )
            for r in rows
        ],
        "excluded": excluded,
        "correlation": {
            "failed_request_ids": failure,
            "deployment_ids": ids("revision_changed"),
            "error_log_ids": ids("log_error"),
            "metric_ids": ids("error_percent"),
            "receipt_ids": ids("event"),
            "basis": "Same scope, deployed revision and five-minute window. Trace-bound records must share the request ID. Timing alone cannot establish causation.",
        },
        "ranked_findings": findings[:3],
        "gaps": gaps,
        "assessment": "conflicting"
        if conflict
        else "inconclusive"
        if len(findings) != 1
        or "recheck_after_deployment" in gaps
        or "change_after_failure" in gaps
        else "provisional",
        "risk": "elevated"
        if failure or unknown or any(r.value > 0 for r in groups["error_percent"])
        else "undetermined",
        "business": {
            "receipt_ids": ids("event"),
            "outcome": "unknown"
            if unknown or not receipts
            else "requires_independent_check",
            "retry": "blocked",
        },
        "proposed_change": proposed,
        "provider": await review(snapshot, rows, authorized_model),
    }
