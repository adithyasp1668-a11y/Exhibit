"""How many requests failed during an incident, counted from the metrics that the alert rules use.

Counts are estimates: Prometheus gives request rates, not a list of requests.
Services call each other, so one failed click can count on more than one service. Never add them up.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from statistics import median
from typing import List, NamedTuple, Optional

from .schemas import Impact, Incident, ServiceImpact
from .tools.prometheus import METRICS, read_range
from .tools.window import parse_time

STOREFRONT = "frontend"  # where Online Boutique's customers arrive
STEP_S = 10  # fine enough to agree with a recovery check, and 24 hours stay under Prometheus' 11,000 points
LOOKBACK = timedelta(minutes=15)  # how long before the alert the failures may have begun
USUAL = timedelta(minutes=15)  # the period before that, which shows the usual error rate
QUIET = timedelta(minutes=5)  # this long at the usual level separates two incidents
LONGEST = timedelta(hours=24)
ALERT_LIMIT_PCT = 5.0  # infra/alerts: above this is always a failure, even if it was already so before the alert


class Sample(NamedTuple):
    at: float
    rate: float  # requests per second
    error_pct: float


def _samples(service: str, start: datetime, end: datetime) -> List[Sample]:
    """Moments with traffic. Without traffic there is no error rate, so nothing is assumed about them."""
    window = (start.isoformat(), end.isoformat(), f"{STEP_S}s")
    errors = dict(read_range(service, "error_rate", *window))
    return [Sample(at, rate, errors[at]) for at, rate in read_range(service, "request_rate", *window) if at in errors]


def _failing(samples: List[Sample], limit: float, fired: float) -> List[Sample]:
    """The stretch of failures that the alert belongs to, from its first bad sample to its last."""
    quiet = QUIET.total_seconds()
    first: Optional[int] = None
    last = normal = 0
    for i, sample in enumerate(samples):
        if sample.error_pct <= limit:
            normal += 1
            continue
        if first is not None and normal * STEP_S >= quiet:
            if samples[last].at >= fired - quiet:
                break  # a later, separate incident
            first = None  # an earlier, separate incident
        if first is None:
            first = i
        last, normal = i, 0
    if first is None or samples[first].at > fired + quiet or samples[last].at < fired - quiet:
        return []
    return samples[first : last + 1]


def _service_impact(service: str, fired: datetime, now: datetime) -> ServiceImpact:
    begin = fired - LOOKBACK
    samples = _samples(service, begin - USUAL, min(now, fired + LONGEST))
    if not any(abs(s.at - fired.timestamp()) <= QUIET.total_seconds() for s in samples):
        return ServiceImpact(service=service, status="no_data")

    before = [s.error_pct for s in samples if s.at < begin.timestamp()]
    usual = median(before) if before else None
    spec = METRICS["error_rate"]
    limit = min(ALERT_LIMIT_PCT, max((usual or 0.0) * spec.ratio, (usual or 0.0) + spec.floor))
    result = ServiceImpact(
        service=service, status="no_extra_failures", failed_requests=0, usual_error_rate_pct=None if usual is None else round(usual, 2)
    )
    failing = _failing([s for s in samples if s.at >= begin.timestamp()], limit, fired.timestamp())
    if not failing:
        return result

    total = sum(s.rate for s in failing) * STEP_S
    failed = sum(s.rate * s.error_pct / 100 for s in failing) * STEP_S
    still = failing[-1] is samples[-1]
    return result.model_copy(
        update={
            "status": "failing" if still else "recovered",
            "failed_requests": round(failed),
            "total_requests": round(total),
            "error_rate_pct": round(failed / total * 100, 2) if total else None,
            "peak_error_rate_pct": round(max(s.error_pct for s in failing), 2),
            "failing_from": datetime.fromtimestamp(failing[0].at, timezone.utc).isoformat(),
            "failing_until": None if still else datetime.fromtimestamp(failing[-1].at, timezone.utc).isoformat(),
        }
    )


def measure(incident: Incident, now: datetime) -> Impact:
    """Raises MetricsUnavailable if Prometheus does not answer, and ValueError if the alert has no usable time."""
    fired = parse_time(incident.firing_time)
    if fired is None:
        raise ValueError(f"{incident.firing_time!r} is not a time")
    # The alerting service can look fine from inside while its callers cannot reach it. The storefront shows what customers got.
    services = dict.fromkeys((incident.service, STOREFRONT))
    return Impact(measured_at=now.isoformat(), services=[_service_impact(s, fired, now) for s in services])
