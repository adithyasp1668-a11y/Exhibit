"""Optional Job -> Report plugin. No credentials, writes or approval from evidence."""

import os
import re
from datetime import datetime, timedelta
from types import SimpleNamespace

from app.v2 import base
from app.v2.contract import Finding, Job, Report, Usage
from app.v2.investigator import member3

from .explain import select
from .memory import evaluate

MECHANISMS = {
    "dns_ok": "Failed resolution can prevent the caller from locating the dependency.",
    "auth_ok": "A failed credential check can block access even when the service is reachable.",
    "endpoints_ready": "A dependency without a ready endpoint may be unable to serve the call.",
    "port_pair": "The caller may be reaching a different listener than intended.",
}

CHECKS = {
    "dns_ok": {
        "name": "Verify the destination name against service discovery.",
        "resolver": "Check resolver health from the caller.",
    },
    "auth_ok": {
        "access": "Review access policy with the service owner.",
        "identity": "Verify the caller identity and credential validity.",
    },
    "endpoints_ready": {
        "health": "Inspect dependency health before restoring traffic.",
        "rollout": "Compare readiness with the last known healthy rollout.",
    },
    "port_pair": {
        "route": "Review the target setting against the approved endpoint.",
        "listener": "Confirm the active listener before proposing a configuration change.",
    },
}


def fresh(item, now):
    try:
        t = datetime.fromisoformat(item.observed_at)
        return (
            not item.stale
            and timedelta(0) <= now - t <= timedelta(minutes=5)
            and bool(re.fullmatch("[0-9a-f]{40}", item.deployed_sha or ""))
        )
    except (TypeError, ValueError):
        return False


def ports(job, failed, rows, binding):
    # Both keys and authoritative connector identities are bound by the host per pair.
    if len(binding) != 8 or binding[:4] != [
        job.workspace,
        job.environment,
        failed.service,
        failed.probe.dependency,
    ]:
        return None, None
    current, key, intended, target = binding[4:]
    if current == intended or not all(
        re.fullmatch("[A-Z][A-Z0-9_]*PORT", k) for k in (key, target)
    ):
        return None, "Port source binding is invalid."
    pair = []
    for source, field in [(current, key), (intended, target)]:
        group = [
            r
            for r in rows
            if r.source == source and field in r.config and r.kind == "deployment"
        ]
        if field == "LISTENER_PORT" and any(
            "PORT" in r.config and r.config["PORT"] != r.config[field] for r in group
        ):
            return (
                None,
                "Port readings disagree with the executor setting. Verify the listener.",
            )
        values = {r.config[field] for r in group}
        if len(values) != 1:
            return (
                None,
                "Port readings are missing or disagree. Confirm both values independently.",
            )
        value = values.pop()
        if not re.fullmatch("[1-9][0-9]{0,4}", value) or int(value) > 65535:
            return None, "Invalid port evidence."
        pair.append((value, group[0].evidence_id))
    return pair, None


async def investigate(
    job: Job, *, memory_lookup=None, policy_allows=None, audit=None
) -> Report:
    now = base.now()
    usage = SimpleNamespace(requests=0, status="insufficient_evidence")

    def empty(reason):
        return Report(
            usage=Usage(**vars(usage)), incident_id=job.incident_id, gaps=[reason]
        )

    if len({r.evidence_id for r in job.evidence}) != len(job.evidence):
        return empty("Duplicate evidence identifiers. Refresh the evidence.")
    if not job.workflow and not job.service:
        return empty("Monitoring incident has no service. Check incident scope.")
    rows = sorted(
        (
            r
            for r in job.evidence
            if r.service
            and (not job.service or r.service == job.service)
            and fresh(r, now)
        ),
        key=lambda r: datetime.fromisoformat(r.observed_at),
        reverse=True,
    )
    failed = next(
        (
            r
            for r in rows
            if r.probe and r.probe.check in ("connection_refused", "call_failed")
        ),
        None,
    )
    if not failed:
        return empty(
            "No fresh failed call with trace and revision. No diagnosis. Business impact unknown."
        )
    p = failed.probe
    scoped = [
        r
        for r in rows
        if r.service == failed.service
        and r.deployed_sha == failed.deployed_sha
        and (
            not r.probe
            or (
                r.probe.dependency == p.dependency
                and r.probe.trace_id in (None, p.trace_id)
            )
        )
    ]
    local = await member3(job.model_copy(update={"evidence": scoped}))
    gaps = list(local.gaps)
    by_id = {r.evidence_id: r for r in scoped}
    findings = []
    for f in local.findings:
        cause = next(
            (
                by_id[i].probe.check
                for i in f.supporting_ids
                if by_id[i].probe.check in CHECKS
            ),
            None,
        )
        if cause:
            findings.append((cause, f))
    binding = os.getenv("EXHIBIT_V2_PORT_BINDING", "").split("/")
    pair, gap = ports(job, failed, scoped, binding)
    if gap:
        gaps.insert(0, gap)
    if pair:
        gaps = [g for g in gaps if "configured port" not in g]
        (old, a), (new, b) = pair
        if old != new:
            conflicts = [
                r.evidence_id for r in scoped if r.probe and r.probe.check == "call_ok"
            ][:5]
            findings.append(
                (
                    "port_pair",
                    Finding(
                        service=failed.service,
                        summary=f"Configured port {old} differs from intended port {new}. Causation remains unconfirmed.",
                        supporting_ids=[failed.evidence_id, a, b],
                        conflicting_ids=conflicts,
                    ),
                )
            )
        else:
            gaps.insert(0, "Ports agree. Investigate other causes.")
    events = [r for r in job.evidence if r.kind == "event" and not r.stale]
    impact = (
        f"{sum(e.healthy is not True for e in events)} of {len(events)} linked events lack confirmed success. Verify outcomes before any retry."
        if events
        else "Business impact unknown."
    )
    symptom = f"{failed.service} to {p.dependency}: " + (
        "connection refused." if p.check == "connection_refused" else "call failed."
    )
    if not findings:
        return Report(
            usage=Usage(**vars(usage)),
            incident_id=job.incident_id,
            risk="medium",
            gaps=[
                symptom + " Cause unknown. Check DNS, readiness and configuration.",
                impact,
                *gaps,
            ][:10],
        )
    ambiguous = (
        len(findings) > 1
        or any(f.conflicting_ids for _, f in findings)
        or any(
            g.startswith(
                ("Some checks", "A deployment", "Port readings", "Invalid port")
            )
            for g in gaps
        )
    )
    choice = None
    status = "insufficient_or_conflicting"
    review = None
    if not ambiguous and findings[0][0] == "port_pair" and (memory_lookup or audit):
        try:
            review = evaluate(
                job, failed, pair, binding, now, memory_lookup, policy_allows
            )
            if audit and review:
                audit(review)
        except Exception:  # noqa: BLE001 - fail closed on external host errors
            review = None
            gaps.append("Memory unavailable. Investigating fresh evidence.")
    if review and review.previous:
        status = "skipped_verified_recurrence"
        gaps.insert(
            0,
            f"Verified prior incident {review.previous}. Request new approval before changing PORT from {old} to {new}. Validate listener, dependency and health before rollout.",
        )
    elif not ambiguous:
        cause, f = findings[0]
        packet = {
            "failure": p.check,
            "signals": {
                f"e{i}": (by_id[k].probe.check if by_id[k].probe else "port_comparison")
                for i, k in enumerate(f.supporting_ids)
            },
            "candidates": [
                {
                    "cause": cause,
                    "citations": [f"e{i}" for i in range(len(f.supporting_ids))],
                    "checks": CHECKS[cause],
                    "explanations": [
                        MECHANISMS[cause],
                        "The check is relevant, but a direct causal link remains uncertain.",
                    ],
                }
            ],
        }
        choice, status = await select(
            job,
            packet,
            (datetime.fromisoformat(job.deadline_at) - base.now()).total_seconds(),
            usage,
        )
    usage.status = "explained" if choice else status
    output = []
    for cause, f in findings[:3]:
        checks = CHECKS[cause]
        action = checks[choice.check] if choice else next(iter(checks.values()))
        why = choice.explanation if choice else ("" if ambiguous else MECHANISMS[cause])
        confidence = (
            "Low confidence. Resolve conflicting or competing evidence first."
            if ambiguous
            else "Moderate confidence. Evidence supports a hypothesis, not a confirmed cause."
        )
        output.append(
            Finding(
                service=f.service,
                summary=" ".join(
                    filter(None, [symptom, f.summary.split(" (")[0], why, action])
                )[:500],
                supporting_ids=f.supporting_ids,
                conflicting_ids=f.conflicting_ids,
                confidence="low" if ambiguous else "medium",
                uncertainty=confidence
                + " After approved correction, repeat the failed request and verify service health and any linked outcomes separately.",
            )
        )
    if len(findings) > 1:
        gaps.insert(
            0,
            "Competing explanations remain. Compare the cited checks before accepting a cause.",
        )
    if len(findings) > 3:
        gaps.insert(
            0, "Additional candidate omitted by report limit. Review all readings."
        )
    if not choice:
        gaps.insert(0, f"Local rules only. Gemini status: {status}.")
    return Report(
        usage=Usage(**vars(usage)),
        incident_id=job.incident_id,
        findings=output,
        model=status if choice else None,
        gaps=[impact, *gaps][:10],
        risk=local.risk,
    )
