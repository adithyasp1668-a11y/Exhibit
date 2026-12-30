from __future__ import annotations

import re
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, SerializationInfo, field_serializer, field_validator

# A Kubernetes DNS-1123 label: what a service or deployment name can look like.
SERVICE_NAME_RE = re.compile(r"^[a-z0-9]([-a-z0-9]*[a-z0-9])?$")


def is_valid_service_name(name: str) -> bool:
    return isinstance(name, str) and len(name) <= 63 and bool(SERVICE_NAME_RE.fullmatch(name))


class AlertIn(BaseModel):
    alert_name: str = Field(..., min_length=1, max_length=200)
    service: str = Field(..., min_length=1, max_length=63)
    metric: str = Field(default="http_request_duration_p95_ms")
    threshold: str = Field(default="> 250ms")
    observed_value: str = Field(default="threshold exceeded")
    firing_time: Optional[str] = None
    severity: str = Field(default="critical")
    summary: Optional[str] = None

    @field_validator("service")
    @classmethod
    def _service_is_k8s_name(cls, v: str) -> str:
        if not is_valid_service_name(v):
            raise ValueError("service must be a Kubernetes name: lowercase letters, digits and '-'")
        return v


# Fault types Exhibit can name (README: Fault scenarios) plus the two it must tell them apart from.
CauseType = Literal["latency", "pod_crash", "oom", "bad_config", "cpu_saturation", "downstream_cascade", "code_defect"]


class Claim(BaseModel):
    text: str
    exhibits: List[str] = Field(default_factory=list)
    status: Literal["supported", "hypothesis"] = "hypothesis"


class Cause(BaseModel):
    rank: int
    service: str
    cause_type: str
    summary: str
    confidence: float = Field(ge=0.0, le=1.0)
    claims: List[Claim] = Field(default_factory=list)


class CorrectedCause(BaseModel):
    service: str
    cause_type: str
    summary: str

    @field_validator("service")
    @classmethod
    def _service_is_k8s_name(cls, v: str) -> str:
        if not is_valid_service_name(v):
            raise ValueError("service must be a Kubernetes name")
        return v


class RecoveryCheck(BaseModel):
    service: str
    metric: str
    unit: str
    limit: float
    checked_at: str
    values: List[float]
    request_rates: List[float]
    below_limit: bool


class SimulatedReading(BaseModel):
    """One metric at the end of a trial run, with and without the command."""

    service: str
    metric: Literal["error_rate", "p95_latency", "restarts"]
    unit: str
    limit: float  # healthy means below this
    without_command: float
    with_command: float


class ActionSimulation(BaseModel):
    """What the command did on a copy of the simulated cluster. A prediction by the simulator, not a measurement."""

    verdict: Literal["recovers", "does_not_recover", "not_needed", "makes_worse"]
    summary: str
    simulated_at: str
    simulated_by: str
    duration_s: int
    recovers_after_s: Optional[int] = None  # set when the verdict is recovers, except for restart alerts
    readings: List[SimulatedReading]  # the alert's own metric first


class FixOption(BaseModel):
    """One fix that was tried on its own copy of the simulated cluster."""

    title: str
    command: str
    proposed: bool  # whether it is the action that was on the case at the time
    simulation: Optional[ActionSimulation] = None  # None if the command does not work, see error
    error: Optional[str] = None


class FixComparison(BaseModel):
    """Several fixes tried from the same moment, best first. Advice: a reviewer chooses."""

    summary: str
    compared_at: str
    compared_by: str
    options: List[FixOption]
    left_out: List[str] = Field(default_factory=list)  # fixes that were not tried, and why


class ChooseFixIn(BaseModel):
    command: str = Field(..., min_length=1, max_length=300)  # as in one of the compared options


class RecoveryConfirmation(BaseModel):
    """What a reviewer found when they looked at the service themselves."""

    recovered: bool
    note: str
    confirmed_by: str
    confirmed_at: str


class WatchReading(BaseModel):
    checked_at: str
    value: float  # the highest of the three samples in one check
    below_limit: bool


# came_back: healthy for a while, then not any more. unknown: the readings do not allow an answer.
WatchStatus = Literal["watching", "recovered", "came_back", "not_recovered", "unknown"]


class RecoveryWatch(BaseModel):
    """The checks that Exhibit makes by itself for a few minutes after a fix ran."""

    status: WatchStatus
    summary: str
    service: str
    metric: Literal["error_rate", "p95_latency"]
    unit: str
    limit: float  # healthy means below this
    started_at: str
    ends_at: str
    finished_at: Optional[str] = None
    healthy_since: Optional[str] = None
    readings: List[WatchReading] = Field(default_factory=list)  # oldest first


class ProposedAction(BaseModel):
    simulation: Optional[ActionSimulation] = None  # the newest trial run
    recovery: Optional[RecoveryCheck] = None  # the newest reading, whoever asked for it
    recovery_watch: Optional[RecoveryWatch] = None  # None if Exhibit cannot measure this alert
    recovery_confirmation: Optional[RecoveryConfirmation] = None
    id: str
    description: str
    command: Optional[str] = None
    status: Literal["none", "pending", "dry_run_ready", "approved", "blocked"] = "none"
    chosen_by: Optional[str] = None  # reviewer who picked it from a comparison; None for the investigation's own proposal
    dry_run_output: Optional[str] = None
    block_reason: Optional[str] = None
    rejected_reason: Optional[str] = None  # why a proposed command was refused by the parser
    dry_run_by: Optional[str] = None
    approved_by: Optional[str] = None
    approval_reason: Optional[str] = None
    blocked_by: Optional[str] = None
    executed_at: Optional[str] = None
    execution_output: Optional[str] = None


class ActionLogEntry(BaseModel):
    event: Literal["dry_run", "approved", "blocked", "failed"]
    actor: str
    timestamp: str
    note: Optional[str] = None


class ReviewIn(BaseModel):
    decision: Literal["accept", "correct", "reject"]
    reason: str = Field(default="", max_length=2000)
    corrected_cause: Optional[CorrectedCause] = None


class ApproveIn(BaseModel):
    reason: str = Field(default="", max_length=2000)  # required when the trial run failed


class BlockIn(BaseModel):
    reason: str = Field(default="", max_length=2000)


class SettleIn(BaseModel):
    # ran and did_not_run answer an unknown outcome; the other two say whether the service recovered.
    result: Literal["ran", "did_not_run", "recovered", "not_recovered"]
    note: str = Field(default="", max_length=2000)  # how the reviewer knows


class ReviewEntry(BaseModel):
    decision: Literal["accept", "correct", "reject"]
    reason: str
    corrected_cause: Optional[CorrectedCause] = None
    reviewer: str = "oncall-engineer"
    timestamp: str


class ServiceEdge(BaseModel):
    caller: str
    callee: str


class ToolLogEntry(BaseModel):
    """One step of the investigation: a tool call, another attempt, a request retry or a model fallback."""

    step: int
    kind: Literal["tool", "attempt", "fallback", "retry"] = "tool"
    tool: str = ""
    args: Dict[str, Any] = Field(default_factory=dict)
    status: str = "ok"  # ok | unavailable | invalid_request
    duration_ms: int = 0
    summary: str
    exhibits: List[str] = Field(default_factory=list)
    attempt: Optional[int] = None
    max_attempts: Optional[int] = None
    retry_delay_s: Optional[float] = None
    edges: List[ServiceEdge] = Field(default_factory=list)

    def stream_event(self) -> Dict[str, Any]:
        event_type = self.kind if self.kind in ("attempt", "retry") else "tool_call"
        return {"type": event_type, **self.model_dump()}


class TimelineEntry(BaseModel):
    time: str
    text: str
    exhibits: List[str] = Field(default_factory=list)
    # "gemini" entries are rebuilt on a rerun; the others are history and stay.
    source: Literal["system", "gemini", "openai"] = "system"


class InvestigationMetrics(BaseModel):
    time_to_diagnosis_s: float = 0.0
    tokens_total: int = 0
    context_tokens_peak: int = 0
    api_requests: int = 0
    cost_usd: float = 0.0
    tool_calls: int = 0
    retries: int = 0
    attempts: int = 1
    max_attempts: int = 1
    model: str = ""


class SimilarIncidentRef(BaseModel):
    id: str
    service: str
    cause_type: str
    summary: str
    confirmed_at: str


class AdversarialCheck(BaseModel):
    status: Literal["passed", "warning"]
    note: str

    @field_validator("status", mode="before")
    @classmethod
    def _old_name(cls, v: Any) -> Any:
        return "passed" if v == "verified" else v  # case files saved before the rename


class AskIn(BaseModel):
    question: str = Field(..., min_length=2, max_length=1000)


class AskOut(BaseModel):
    answer: str
    cited_exhibits: List[str] = Field(default_factory=list)


class ServiceImpact(BaseModel):
    """Requests that one service answered with an error during an incident. A missing number was not measured; it is not zero."""

    service: str
    # failing: the newest reading is still above the usual level. no_extra_failures: it never rose above it, so none are counted.
    status: Literal["failing", "recovered", "no_extra_failures", "no_data"]
    failed_requests: Optional[int] = None
    total_requests: Optional[int] = None  # all requests from failing_from until failing_until
    error_rate_pct: Optional[float] = None
    peak_error_rate_pct: Optional[float] = None
    usual_error_rate_pct: Optional[float] = None
    failing_from: Optional[str] = None
    failing_until: Optional[str] = None


class Impact(BaseModel):
    measured_at: str
    services: List[ServiceImpact]


class AutomationCheck(BaseModel):
    """One limit for automatic fixes, and whether this incident met it."""

    label: str
    ok: bool
    detail: str


class Automation(BaseModel):
    """What Exhibit did with this incident by itself. None on an incident that people handled from the start."""

    status: Literal["working", "watching", "fixed", "handed_over"]
    step: str
    started_at: str
    finished_at: Optional[str] = None
    reason: Optional[str] = None  # why a person has to continue, or how the recovery was shown
    checks: List[AutomationCheck] = Field(default_factory=list)


IncidentStatus = Literal["new", "investigating", "diagnosed", "confirmed", "rejected", "failed"]


class CodeCheck(BaseModel):
    """What GitHub and the running service showed. None: that could not be told."""

    checked_at: str
    code_changed: Optional[bool] = None  # the fix is on the default branch
    answers: Optional[bool] = None  # the health address answered with 200
    running_revision: Optional[str] = None
    deployed: Optional[bool] = None  # the running revision contains the merge


class CodeFix(BaseModel):
    """A change of one file, from its dry run to the check after the deployment (see code_fix.py)."""

    id: str
    status: Literal["checked", "blocked", "opening", "failed", "open", "closed", "merged", "working", "not_working"] = "checked"
    repository: str
    path: str
    before: str  # these two may hold secrets of the repository, so only the store gets them (see below)
    after: str
    diff: str  # redacted
    reason: str
    author: str
    created_at: str
    base_revision: str
    file_version: str
    decided_by: Optional[str] = None
    branch: Optional[str] = None
    base_branch: Optional[str] = None
    commit: Optional[str] = None
    pull_number: Optional[int] = None
    pull_url: Optional[str] = None
    tests: Optional[Literal["none", "running", "passed", "failed"]] = None
    merged_revision: Optional[str] = None
    check: Optional[CodeCheck] = None
    settled_by: Optional[str] = None
    settled_at: Optional[str] = None
    note: Optional[str] = None

    @field_serializer("before", "after")
    def _private(self, value: str, info: SerializationInfo) -> str:
        return value if (info.context or {}).get("private") else ""


class CodeFixIn(BaseModel):
    path: str = Field(min_length=1, max_length=300)
    before: str = Field(min_length=10, max_length=8000)
    after: str = Field(max_length=8000)
    reason: str = Field(min_length=10, max_length=1000)


class CodeFixResultIn(BaseModel):
    working: bool
    note: str = Field(min_length=5, max_length=1000)


class SourceReference(BaseModel):
    exhibit_id: str
    repository: str
    revision: str


class SourceReview(SourceReference):
    path: str
    line: int
    signal: str
    runtime: List[str]
    suggestion: Optional[str] = None


class Incident(BaseModel):
    id: str
    alert_name: str
    service: str
    metric: str
    threshold: str
    observed_value: str
    firing_time: str
    status: IncidentStatus = "new"
    severity: str = "critical"
    summary: str
    metrics: Optional[InvestigationMetrics] = None
    tool_log: List[ToolLogEntry] = Field(default_factory=list)
    causes: List[Cause] = Field(default_factory=list)
    unknowns: List[str] = Field(default_factory=list)
    timeline: List[TimelineEntry] = Field(default_factory=list)
    initial_suggestion: Optional[str] = None  # Review text only; never consumed by an action route.
    proposed_action: Optional[ProposedAction] = None
    fix_comparison: Optional[FixComparison] = None  # the newest one
    code_fix: Optional[CodeFix] = None  # the newest one
    source_review: Optional[SourceReview] = None
    source_ref: Optional[SourceReference] = None
    automation: Optional[Automation] = None
    action_log: List[ActionLogEntry] = Field(default_factory=list)
    reviews: List[ReviewEntry] = Field(default_factory=list)
    corrected_cause: Optional[CorrectedCause] = None
    submitted_by: Optional[str] = None  # reviewer who submitted the alert; None for Alertmanager
    alert_fingerprint: Optional[str] = None  # Alertmanager's id, so a repeated notification is not a new incident
    data_source: Literal["cluster", "simulated"] = "cluster"
    runbook_used: Optional[str] = None
    similar_incidents: List[SimilarIncidentRef] = Field(default_factory=list)
    # memory: the proven solution of an earlier incident fitted, so no AI model was asked. None: not diagnosed, or an older case.
    decision_source: Optional[Literal["memory", "model"]] = None
    solved_like: Optional[str] = None  # the earlier incident whose solution was reused
    review_before_dry_run: bool = False
    inconclusive: bool = False
    adversarial_check: Optional[AdversarialCheck] = None
    impact: Optional[Impact] = None
    error: Optional[str] = None


class AuditEntry(BaseModel):
    id: int
    event: str
    payload: Dict[str, Any]
    timestamp: str


TransactionKind = Literal["simulation", "comparison", "dry_run", "execute", "recovery_check"]
# interrupted: Exhibit cannot tell whether the step took effect.
TransactionStatus = Literal["running", "succeeded", "failed", "interrupted"]


class Transaction(BaseModel):
    """One attempt by Exhibit to run a step of an action."""

    id: int
    incident_id: str
    action_id: str
    kind: TransactionKind
    status: TransactionStatus
    actor: str
    command: Optional[str] = None
    started_at: str
    finished_at: Optional[str] = None
    detail: Optional[str] = None  # what the step returned, or why it did not succeed


IncompleteReason = Literal["stuck", "outcome_unknown", "recovery_not_confirmed"]


class IncompleteTransaction(BaseModel):
    """A step that needs someone's attention before the incident can be called fixed."""

    transaction: Transaction
    reason: IncompleteReason
    next_step: str


class ConfigOut(BaseModel):
    data_source: Literal["cluster", "simulated"]
    models: List[str]
    ai_provider: Optional[Literal["gemini", "openai"]] = None
    ai_providers: Dict[str, List[str]] = Field(default_factory=dict)
    reviewers_configured: bool
    repositories: Dict[str, str] = Field(default_factory=dict)  # the source code behind a service


class ReadyOut(BaseModel):
    status: Literal["ready"] = "ready"


class ErrorOut(BaseModel):
    detail: str


class AlertmanagerAlert(BaseModel):
    status: str = "firing"
    labels: Dict[str, str] = Field(default_factory=dict)
    annotations: Dict[str, str] = Field(default_factory=dict)
    startsAt: Optional[str] = None
    fingerprint: Optional[str] = None


class AlertmanagerWebhook(BaseModel):
    """The parts of Alertmanager's v4 webhook payload that Exhibit uses."""

    alerts: List[AlertmanagerAlert] = Field(default_factory=list, max_length=100)


# Structured output schema for Gemini final diagnosis
class GeminiClaimOut(BaseModel):
    text: str
    exhibits: List[str] = Field(default_factory=list)


class GeminiCauseOut(BaseModel):
    rank: int
    service: str
    cause_type: CauseType
    summary: str
    confidence: float = Field(ge=0, le=1)

    @field_validator("service")
    @classmethod
    def validate_model_service(cls, value: str) -> str:
        if not is_valid_service_name(value):
            raise ValueError("Invalid service in diagnosis")
        return value

    claims: List[GeminiClaimOut] = Field(default_factory=list)


class GeminiActionOut(BaseModel):
    description: str
    command: Optional[str] = None


class GeminiTimelineOut(BaseModel):
    time: str
    text: str
    exhibits: List[str] = Field(default_factory=list)


class GeminiDiagnosisOut(BaseModel):
    causes: List[GeminiCauseOut] = Field(default_factory=list)
    unknowns: List[str] = Field(default_factory=list)
    timeline: List[GeminiTimelineOut] = Field(default_factory=list)
    proposed_action: Optional[GeminiActionOut] = None
