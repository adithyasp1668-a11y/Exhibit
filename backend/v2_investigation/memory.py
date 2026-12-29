"""Private, pure decision logic. Only the host may supply verified history."""

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True)
class Signature:
    workspace: str
    environment: str
    service: str
    dependency: str
    revision: str
    current: int
    intended: int
    digest: str
    version: int = 1


@dataclass(frozen=True)
class Resolution:
    signature: Signature
    incident_id: str
    verified_at: datetime
    independently_verified: bool
    successful: bool
    approved_action: tuple[str, int, int]


@dataclass(frozen=True)
class Review:
    signature: Signature
    evidence_ids: tuple[str, ...]
    reason: str
    previous: str | None = None

    @property
    def prevention(self):
        return {
            "service": self.signature.service,
            "setting": "PORT",
            "must_equal": self.signature.intended,
            "require_listener_match": True,
            "require_health_check": True,
            "require_dependency_probe": True,
            "requires_new_approval": True,
        }


def evaluate(job, failed, pair, binding, now, lookup, policy):
    """Called only after fresh, unambiguous two-source port validation."""
    probe = failed.probe
    (old, a), (new, b) = pair
    if (
        probe.check != "connection_refused"
        or not probe.trace_id
        or failed.source != binding[4]
        or failed.healthy is True
        or binding[5::2] != ["LISTENER_PORT", "EXPECTED_PORT"]
        or not job.workspace
        or not job.environment
    ):
        return None
    relevant = [
        r
        for r in job.evidence
        if r.service == failed.service
        and (
            r.kind == "deployment"
            or (r.probe and r.probe.dependency == probe.dependency)
        )
    ]
    oldest = now
    for r in relevant:
        observed = datetime.fromisoformat(r.observed_at)
        if (
            r.stale
            or r.deployed_sha != failed.deployed_sha
            or not timedelta(0) <= now - observed <= timedelta(minutes=5)
        ):
            return None
        oldest = min(oldest, observed)
        if r.probe and r.probe.check != "connection_refused":
            return None
        if r.evidence_id == a and r.config.get("PORT") != old:
            return None
        for key, value in (
            ("PORT", old),
            ("LISTENER_PORT", old),
            ("EXPECTED_PORT", new),
        ):
            if key in r.config and r.config[key] != value:
                return None
    if datetime.fromisoformat(job.deadline_at) <= now:
        return None
    fields = [
        1,
        binding,
        failed.deployed_sha,
        job.workflow,
        job.step,
        failed.kind,
        probe.check,
        "port_mismatch",
        old,
        new,
    ]
    digest = hashlib.sha256(
        json.dumps(fields, separators=(",", ":")).encode()
    ).hexdigest()
    sig = Signature(
        job.workspace,
        job.environment,
        failed.service,
        probe.dependency,
        failed.deployed_sha,
        int(old),
        int(new),
        digest,
    )

    def result(reason, prior=None):
        return Review(sig, (failed.evidence_id, a, b), reason, prior)

    if lookup is None:
        return result("disconnected")
    matches = lookup(sig)
    if not matches:
        return result("miss")
    if len(matches) != 1:
        return result("ambiguous")
    record = matches[0]
    if not isinstance(record, Resolution) or record.signature != sig:
        return result("incompatible")
    if (
        record.successful is not True
        or record.independently_verified is not True
        or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", record.incident_id)
        or record.incident_id == job.incident_id
        or not now - timedelta(days=30) <= record.verified_at < oldest
        or record.approved_action != ("PORT", sig.current, sig.intended)
    ):
        return result("unverified_or_expired")
    if policy is None or policy(sig, record.approved_action) is not True:
        return result("policy_denied")
    return result("verified_match", record.incident_id)
