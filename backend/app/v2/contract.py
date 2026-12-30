"""What goes in and out of V2. The published schema in docs/contracts/v2-openapi.json is generated from this file.

Who sends what:
    a source (Member 4)        Event, ServiceSnapshot, Observation
    the investigator (Member 3) reads Job, returns Report
    a person (Member 1's page) Review, OutcomeIn, PlanIn, Decision, Execution, Settlement, Closing
    everything else is what Exhibit answers
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Any, Dict, List, Literal, Optional, Union

import yaml
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictFloat, StrictInt, ValidationError, field_validator, model_validator

from ..tools.redact import redact_text

MAX_SEQUENCE = 1000
Slug = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")]
# No "@", spaces or query strings, so an email address or a signed link is refused.
Reference = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")]
EvidenceRef = Annotated[str, Field(pattern=r"^[a-z][a-z0-9+.-]{0,31}://[A-Za-z0-9._/-]{1,256}$")]
Version = Annotated[StrictInt, Field(ge=1, le=1_000_000)]


class WorkflowError(ValueError):
    """A workflow file cannot be used."""


class Workflow(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: Slug
    version: Version
    steps: List[Slug] = Field(min_length=1, max_length=50)

    @field_validator("steps")
    @classmethod
    def _unique(cls, steps: List[str]) -> List[str]:
        repeated = sorted({step for step in steps if steps.count(step) > 1})
        if repeated:
            raise ValueError("duplicate step names: " + ", ".join(repeated))
        return steps


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    event_id: Reference
    transaction_id: Reference
    workflow: Slug
    workflow_version: Version
    sequence: Annotated[StrictInt, Field(ge=1, le=MAX_SEQUENCE)]
    operation: Slug
    # "rejected" means the operation definitely did not happen. "timed_out" means nobody knows.
    status: Literal["succeeded", "rejected", "timed_out"]
    occurred_at: AwareDatetime
    evidence_ref: EvidenceRef

    @field_validator("occurred_at", mode="before")
    @classmethod
    def _text(cls, value: Any) -> Any:
        if not isinstance(value, datetime) and not (isinstance(value, str) and "T" in value):
            raise ValueError("must be an ISO 8601 time with a time zone")
        return value

    @field_validator("occurred_at")
    @classmethod
    def _utc(cls, value: datetime) -> datetime:
        return value.astimezone(timezone.utc)

    def canonical(self) -> str:
        """The same event always gives the same text, whatever its key order or time zone."""
        return json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))


def describe(errors: List[Any]) -> str:
    """Which fields are wrong. Never repeats the value, which may be something that should not have been sent."""
    return "; ".join(
        ".".join(str(part) for part in error["loc"] if part != "body") + ": "
        # The usual text for an unknown "type" repeats what was sent.
        + (f"type must be one of {error['ctx']['expected_tags']}" if error["type"] == "union_tag_invalid" else error["msg"])
        for error in errors
    ).lstrip(": ")


def load_workflow(path: Union[str, Path]) -> Workflow:
    path = Path(path)
    try:
        return Workflow.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    except ValidationError as error:
        raise WorkflowError(f"{path.name}: {describe(error.errors())}") from None
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as error:
        raise WorkflowError(f"{path.name}: cannot be read ({type(error).__name__})") from None


def load_workflows(directory: Union[str, Path]) -> List[Workflow]:
    paths = sorted(p for p in Path(directory).glob("*") if p.suffix in (".yaml", ".yml"))
    if not paths:
        raise WorkflowError(f"No workflow files in {directory}")
    return [load_workflow(path) for path in paths]


class ServiceSample(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    service: Slug
    requests_per_second: float | None = Field(ge=0)
    error_percent: float | None = Field(ge=0, le=100)
    p95_ms: float | None = Field(ge=0)
    unavailable: bool = False


class ServiceSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sampled_at: AwareDatetime
    services: List[ServiceSample] = Field(min_length=1, max_length=50)

    @field_validator("services")
    @classmethod
    def unique_services(cls, services: List[ServiceSample]) -> List[ServiceSample]:
        if len({sample.service for sample in services}) != len(services):
            raise ValueError("Duplicate service")
        return services


# --- what a source reports about a service (Member 4) ---

Revision = Annotated[str, Field(pattern=r"^([0-9a-f]{40}|sha256:[0-9a-f]{64})$")]
ConfigKey = Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]{0,63}$")]
ConfigValue = Annotated[str, Field(pattern=r"^[A-Za-z0-9._:/-]{0,200}$")]
Reason = Annotated[str, Field(min_length=5, max_length=400)]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
EvidenceId = Annotated[str, Field(pattern=r"^(event|observation):[a-z][a-z0-9_-]{0,63}/[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


def _not_secret(key: str, value: str) -> None:
    if redact_text(f"{key}={value}") != f"{key}={value}":
        raise ValueError(f"{key} looks like a credential, which must never be sent")


class Probe(_In):
    """One narrow check of how `service` reaches `dependency`. The investigator draws its findings from these alone."""
    dependency: Slug
    check: Literal["call_ok", "call_failed", "connection_refused", "dns_ok", "endpoints_ready", "auth_ok", "error_percent",
                   "log_error", "revision_changed"]
    trace_id: Optional[Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]] = None
    value: Union[StrictInt, StrictFloat, None] = Field(default=None, description="1 passed or 0 failed for dns_ok, endpoints_ready and auth_ok. 0 to 100 for error_percent. Otherwise left out.")

    @model_validator(mode="after")
    def _complete(self) -> "Probe":
        if self.check in ("call_ok", "call_failed", "connection_refused", "log_error") and not self.trace_id:
            raise ValueError(f"{self.check} needs the trace_id of the request")
        if self.check in ("dns_ok", "endpoints_ready", "auth_ok"):
            fits = type(self.value) is int and self.value in (0, 1)
        elif self.check == "error_percent":
            fits = self.value is not None and 0 <= self.value <= 100
        else:
            fits = self.value is None
        if not fits:
            raise ValueError(f"this value does not fit {self.check}")
        return self


class Observation(_In):
    """One permitted reading of one service. The workspace, environment and source come from the credential."""
    evidence_id: Reference
    service: Slug
    # "request" repeats what a customer does and is the only kind that can prove recovery.
    kind: Literal["request", "metric", "log", "trace", "deployment"]
    observed_at: AwareDatetime
    fresh_for_s: Annotated[StrictInt, Field(ge=10, le=3600)]
    deployed_sha: Optional[Revision] = None
    healthy: Optional[bool] = None
    config: Dict[ConfigKey, ConfigValue] = Field(default_factory=dict, max_length=20)
    probe: Optional[Probe] = None
    summary: str = Field(min_length=1, max_length=500)

    @field_validator("observed_at")
    @classmethod
    def _utc(cls, value: datetime) -> datetime:
        return value.astimezone(timezone.utc)

    @field_validator("summary")
    @classmethod
    def _redacted(cls, value: str) -> str:
        return redact_text(value)  # a second filter. The source has to redact before it sends.

    @model_validator(mode="after")
    def _complete(self) -> "Observation":
        if self.kind == "request" and self.healthy is None:
            raise ValueError("a request check must say whether it was healthy")
        if self.probe and not re.fullmatch("[0-9a-f]{40}", self.deployed_sha or ""):
            raise ValueError("a probe needs the Git revision that was running in deployed_sha")
        for key, value in self.config.items():
            _not_secret(key, value)
        return self


# --- the only changes that exist. No free text, shell or SQL can be proposed. ---

class SetConfig(_In):
    type: Literal["set_config"]
    key: ConfigKey
    from_value: ConfigValue
    to_value: ConfigValue

    @model_validator(mode="after")
    def _real(self) -> "SetConfig":
        _not_secret(self.key, self.from_value + self.to_value)
        if self.from_value == self.to_value:
            raise ValueError("nothing would change")
        return self


class DeployRevision(_In):
    type: Literal["deploy_revision"]
    revision: Revision


Change = Annotated[Union[SetConfig, DeployRevision], Field(discriminator="type")]


# --- the investigator's side (Member 3) ---

class Evidence(BaseModel):
    evidence_id: EvidenceId
    kind: Literal["event", "request", "metric", "log", "trace", "deployment"]
    source: str
    service: Optional[str]
    observed_at: str
    received_at: Optional[str] = None  # when Exhibit stored it, by Exhibit's own clock. Always set by Exhibit
    stale: bool
    healthy: Optional[bool]
    deployed_sha: Optional[str]
    config: Dict[str, str]
    probe: Optional[Probe]
    summary: str
    evidence_ref: Optional[str]


class Job(BaseModel):
    """What the investigator gets, once per incident. Only this evidence may be cited."""
    incident_id: str
    workspace: str
    environment: str
    workflow: Optional[str]  # null when monitoring opened the incident. Then only service is known
    step: Optional[str]
    service: Optional[str] = None
    problem: str
    opened_at: str
    deadline_at: str
    evidence: List[Evidence]


class Finding(_In):
    service: Slug
    summary: str = Field(min_length=1, max_length=500)
    supporting_ids: List[EvidenceId] = Field(min_length=1, max_length=20)
    conflicting_ids: List[EvidenceId] = Field(default_factory=list, max_length=20)
    uncertainty: str = Field(default="", max_length=300)
    # The investigator's own word for how sure it is. null: it did not say. No number, because none was ever measured.
    confidence: Optional[Literal["low", "medium", "high"]] = None


class Usage(_In):
    """What an investigation really asked a model. Every request that left counts, also a failed one."""
    provider: Optional[str] = Field(default=None, max_length=40)
    model: Optional[str] = Field(default=None, max_length=100)
    requests: Annotated[StrictInt, Field(ge=0, le=20)]
    status: str = Field(default="", max_length=100)
    input_tokens: Optional[Annotated[StrictInt, Field(ge=0)]] = None
    output_tokens: Optional[Annotated[StrictInt, Field(ge=0)]] = None


class Prevention(_In):
    """Advice for people. Exhibit runs nothing from it."""
    check: Literal["intended_config", "endpoint_exists", "healthy_before_deploy", "duplicate_protection"]
    service: Slug
    key: Optional[ConfigKey] = None
    expected: Optional[ConfigValue] = None
    summary: str = Field(min_length=5, max_length=300)


class Report(_In):
    """The most likely cause first. No findings means the evidence was not enough, which is a valid answer."""
    incident_id: str
    model: Optional[str] = Field(default=None, max_length=100)
    findings: List[Finding] = Field(default_factory=list, max_length=3)
    gaps: List[Annotated[str, Field(min_length=1, max_length=300)]] = Field(default_factory=list, max_length=10)
    risk: Literal["low", "medium", "high", "unknown"] = "unknown"
    # For the service of the first finding. A suggestion only: a person has to propose the plan.
    proposed_change: Optional[Change] = None
    usage: Optional[Usage] = None  # null: the investigator did not say. That is not the same as no request
    prevention: List[Prevention] = Field(default_factory=list, max_length=5)

    @model_validator(mode="after")
    def _grounded(self) -> "Report":
        if self.model and self.usage and not self.usage.requests:
            raise ValueError("a model that was not asked can't have answered")
        if self.proposed_change and not self.findings:
            raise ValueError("a change needs a finding")
        return self

    def cited(self) -> set:
        return {i for finding in self.findings for i in (*finding.supporting_ids, *finding.conflicting_ids)}


# --- verified solutions (Member 3 recognises a failure, Exhibit stores and checks) ---

class Fingerprint(_In):
    """The same value for the same kind of failure. `parts` is what a person may see of it."""
    version: Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,31}$")]
    value: Digest
    parts: Dict[Slug, Annotated[str, Field(max_length=200)]] = Field(default_factory=dict, max_length=20)


class MemoryMatch(_In):
    resolution_id: Optional[str] = Field(default=None, max_length=64)  # null: none of the candidates fits
    reason: str = Field(min_length=1, max_length=300)
    supporting_ids: List[EvidenceId] = Field(default_factory=list, max_length=20)
    conflicting_ids: List[EvidenceId] = Field(default_factory=list, max_length=20)
    confidence: Optional[Literal["low", "medium", "high"]] = None
    uncertainty: str = Field(default="", max_length=300)


class Resolution(BaseModel):
    """A change that worked once, as proven by a source. It carries no approval, so using it again needs a new one."""
    resolution_id: str
    environment: str
    incident_id: str
    plan_id: str
    fingerprint: Fingerprint
    service: str
    check_service: str
    cause: str
    evidence_ids: List[str]
    change: Change
    base_revision: str
    prevention: List[Prevention]
    verified_at: str
    verification_ids: List[str]
    withdrawn_at: Optional[str]
    withdrawn_reason: str
    times_matched: int
    last_matched_at: Optional[str]


class ResolutionPage(BaseModel):
    workspace: str
    items: List[Resolution]
    total: int


class Analysis(BaseModel):
    """How the investigation came to its answer."""
    decision_source: Literal["memory", "model", "rules", "none"]
    provider: Optional[str] = None
    model: Optional[str] = None
    model_requests: Optional[int] = None  # null: nobody reported it
    fallback_reason: str = ""
    memory: Literal["hit", "miss", "unavailable", "off"] = "off"
    memory_detail: str = ""
    resolution_id: Optional[str] = None
    previous_incident_id: Optional[str] = None


# --- what a person sends ---

class Cause(_In):
    service: Slug
    summary: str = Field(min_length=5, max_length=500)
    evidence_ids: List[EvidenceId] = Field(min_length=1, max_length=20)


class Review(_In):
    """accept: the first finding is right. correct: this is the cause instead. reject: none is right."""
    decision: Literal["accept", "correct", "reject"]
    reason: Reason
    cause: Optional[Cause] = None

    @model_validator(mode="after")
    def _matches(self) -> "Review":
        if (self.decision == "correct") != (self.cause is not None):
            raise ValueError("a cause belongs to a correction, and only there")
        return self


class OutcomeIn(_In):
    """What really became of a customer's transaction, from its receipt. Exhibit records it and does not check it."""
    outcome: Literal["completed", "refunded", "cancelled"]
    evidence_ref: EvidenceRef
    reason: Reason
    seen_updated_at: str = Field(max_length=40)  # updated_at as the person saw it


class PlanIn(_In):
    service: Slug
    # The service whose request check must fail now and pass afterwards. The same service unless a caller shows the problem.
    check_service: Optional[Slug] = None
    base_revision: Revision
    change: Change
    evidence_ids: List[EvidenceId] = Field(min_length=1, max_length=20)
    reason: Reason


class Decision(_In):
    decision: Literal["approve", "reject"]
    reason: Reason
    plan_digest: Digest


class Execution(_In):
    plan_digest: Digest


class Settlement(_In):
    """A person settles what Exhibit cannot find out. It needs an observation from after the change was sent."""
    outcome: Literal["applied", "not_applied", "not_recovered"]
    evidence_id: EvidenceId
    reason: Reason


class Closing(_In):
    reason: Reason


# --- what Exhibit answers ---

class Accepted(BaseModel):
    evidence_id: str
    duplicate: bool


class Check(BaseModel):
    check: str
    ok: bool
    detail: str


class Outcome(BaseModel):
    outcome: Literal["completed", "refunded", "cancelled"]
    evidence_ref: str
    reason: str
    recorded_by: str
    recorded_at: str


class StepOut(BaseModel):
    name: str
    status: Literal["succeeded", "rejected", "timed_out", "not_reported", "conflicting"]


class TransactionOut(BaseModel):
    transaction_id: str
    environment: str
    workflow: str
    workflow_version: int
    updated_at: str
    state: Literal["complete", "incomplete", "in_progress", "uncertain"]
    reason: str
    failed_step: Optional[str]
    missing_sequences: List[int]
    steps: List[StepOut]
    recovery_available: bool
    outcome: Optional[Outcome]  # as a person recorded it. null again as soon as a newer event arrives
    settled: bool  # complete, or a person recorded the outcome
    incident_id: Optional[str]


class EventOut(BaseModel):
    event_id: str
    sequence: int
    operation: str
    status: str
    occurred_at: str
    evidence_ref: str
    source: str
    received_at: str


class ConflictOut(EventOut):
    reason: str


class Retry(BaseModel):
    allowed: bool
    checks: List[Check]


class TransactionDetail(TransactionOut):
    timeline: List[EventOut]
    conflicts: List[ConflictOut]
    retry: Retry


class TransactionPage(BaseModel):
    workspace: str
    items: List[TransactionOut]
    total: int


class Investigation(BaseModel):
    status: Literal["waiting", "running", "done", "failed"]
    detail: str


class ReviewOut(BaseModel):
    decision: Literal["accept", "correct", "reject"]
    reason: str
    cause: Optional[Cause]
    reviewed_by: str
    reviewed_at: str


class IncidentOut(BaseModel):
    incident_id: str
    environment: str
    workflow: Optional[str]  # with step: a transaction opened it. With service: monitoring did
    step: Optional[str]
    service: Optional[str]
    problem: Literal["rejected", "timed_out", "conflicting", "request_failed"]
    title: str
    status: Literal["open", "closed"]
    opened_at: str
    updated_at: str
    closed_at: Optional[str]
    affected: int
    unresolved: int
    service_state: Literal["unknown", "failing", "healthy"]
    business_state: Literal["open", "settled"]  # stays open when monitoring opened it, because no transaction is known
    investigation: Investigation
    analysis: Optional[Analysis] = None  # null until the investigation ended


class IncidentPage(BaseModel):
    workspace: str
    items: List[IncidentOut]
    total: int


PlanState = Literal[
    "blocked",  # a test failed or a limit was not met when it was proposed
    "proposed", "approved", "rejected", "expired", "invalidated",
    "executing", "unknown", "failed",  # sent, nobody knows, definitely not applied
    "applied", "verified", "not_recovered",  # applied is not verified
]


class TestResult(BaseModel):
    name: str
    ok: bool
    detail: str


class Verification(BaseModel):
    result: Literal["waiting", "verified", "not_recovered"]
    checked_at: str
    checks: List[Check]
    evidence_ids: List[str]


PlanAction = Literal["approve", "reject", "execute", "verify", "reconcile"]


class PlanOut(BaseModel):
    plan_id: str
    incident_id: str
    environment: str
    service: str
    check_service: str
    state: PlanState
    base_revision: str
    change: Change
    evidence_ids: List[str]
    reason: str
    tests: List[TestResult]
    rollback: str
    policy_revision: str
    plan_digest: str
    expires_at: str
    proposed_by: str
    proposed_at: str
    approved_by: Optional[str]
    approved_at: Optional[str]
    dispatched_by: Optional[str]
    dispatched_at: Optional[str]
    applied_at: Optional[str]
    detail: str  # why it is in this state
    checks: List[Check]  # right now, while it can still be approved or sent
    allowed_actions: List[PlanAction]  # what the server would let the signed-in person do right now
    verification: Optional[Verification]


class PlanPage(BaseModel):
    workspace: str
    items: List[PlanOut]
    total: int


class IncidentDetail(IncidentOut):
    transactions: List[TransactionOut]
    evidence: List[Evidence]
    report: Optional[Report]
    review: Optional[ReviewOut]
    plans: List[PlanOut]
    close_checks: List[Check]


class AuditOut(BaseModel):
    id: int
    occurred_at: str
    environment: str
    incident_id: Optional[str]
    plan_id: Optional[str]
    actor: str
    actor_type: Literal["person", "system", "source"]
    kind: Literal["incident", "investigation", "diagnosis", "transaction", "proposal", "approval", "rejection",
                  "execution", "verification", "reconciliation", "memory", "sandbox"]
    result: str
    reason: str
    data: Dict[str, Any]


class AuditPage(BaseModel):
    workspace: str
    items: List[AuditOut]
    total: int


class SnapshotOut(BaseModel):
    source: str
    environment: Optional[str]  # from the credential. null: stored before Exhibit kept it
    sampled_at: str
    received_at: str
    stale: bool
    services: List[ServiceSample]
    observations: List[Evidence]  # this source's newest request check of each of these services, or else its newest reading


class SnapshotList(BaseModel):
    sources: List[SnapshotOut]


class EnvironmentList(BaseModel):
    workspace: str
    items: List[str]


class Capability(BaseModel):
    name: Literal["metrics", "business_events", "request_checks", "logs", "traces", "configuration", "repository_access",
                  "approved_execution"]
    granted: bool  # what the server would accept right now
    detail: str
    last_received_at: Optional[str]  # what really arrived


class ConnectedSource(BaseModel):
    source: str
    credential: Literal["api_key", "server"]
    key_id: Optional[str]
    may_send: List[str]
    last_received_at: Optional[str]
    status: Literal["receiving", "quiet", "never"]


class ConnectedService(BaseModel):
    service: str
    source: str
    last_observed_at: str
    stale: bool
    healthy: Optional[bool]  # null: no request check


class EnvironmentConnection(BaseModel):
    environment: str
    profile: Literal["observe", "recommend", "controlled"]
    capabilities: List[Capability]
    sources: List[ConnectedSource]
    services: List[ConnectedService]


class ConnectionOut(BaseModel):
    workspace: str
    environments: List[EnvironmentConnection]


class PolicyOut(BaseModel):
    environment: str
    mode: Literal["observe", "recommend", "controlled"]
    services: List[str]
    changes: List[str]
    config_keys: List[str]
    separate_approver: bool
    plan_valid_s: int
    executor_connected: bool
    policy_revision: str


class Problem(BaseModel):
    """Every refusal of /api/v2 has this shape. `message` is written for people and never repeats a value that was sent."""
    code: Literal["bad_request", "unauthorized", "forbidden", "not_found", "conflict", "invalid_request", "unavailable",
                  "request_failed", "rate_limited"]
    message: str
    detail: str
    request_id: str
    retryable: bool
