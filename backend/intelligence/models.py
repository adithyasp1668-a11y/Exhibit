from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

ID = Annotated[
    str, StringConstraints(pattern=r"^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$")
]
Name = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9-]{0,62}$")]
Time = Annotated[
    str, StringConstraints(pattern=r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$")
]
Trace = Annotated[str, StringConstraints(pattern="^[0-9a-f]{32}$")]
Span = Annotated[str, StringConstraints(pattern="^[0-9a-f]{16}$")]
Fault = Literal["unavailable", "latency", "bad_endpoint", "operation_rejected"]
Source = Literal["prometheus", "jaeger", "kubernetes", "loki", "journal"]


def stamp(t=None):
    return (
        (t or datetime.now(UTC))
        .astimezone(UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def dt(t):
    return datetime.fromisoformat(t)


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class InvestigationInput(Record):
    incident_id: ID
    job_id: ID
    environment_id: Literal["exibit-lab"]
    window_start: Time
    window_end: Time
    alert_ids: list[ID]
    evidence_version: int = Field(ge=1)
    evidence_ids: list[ID]
    model_id: Annotated[str, StringConstraints(pattern=r"^(?:gemini|gpt)-[A-Za-z0-9._-]+$")]
    max_calls: int = Field(ge=0, le=3)
    deadline_at: Time

    @model_validator(mode="after")
    def valid(self):
        dt(self.deadline_at)
        if (dt(self.window_end) - dt(self.window_start)).total_seconds() != 300:
            raise ValueError("expected five minutes")
        return self


class Evidence(Record):
    evidence_id: ID
    incident_id: ID
    evidence_version: int
    source: Source
    service: Name
    namespace: Literal["boutique"]
    query: str
    window_start: Time
    window_end: Time
    observed_at: Time | None
    received_at: Time
    status: Literal["ok", "empty", "stale", "unavailable"]
    value: int | float | None = Field(allow_inf_nan=False, ge=0)
    unit: Literal["bool", "ms", "count"] | None
    excerpt: str
    source_ref: str
    trace_id: Trace | None
    span_id: Span | None


class Candidate(Record):
    service: Name
    fault_type: Fault
    citations: list[ID] = Field(min_length=1, max_length=6)


class Proposal(Record):
    candidates: list[Candidate] = Field(max_length=3)
    unknown: bool
    checks: list[str] = Field(max_length=3)


class Hypothesis(Record):
    hypothesis_id: str
    service: Name
    fault_type: Fault
    rationale: str
    supporting_ids: list[ID]
    contradicting_ids: list[ID]
    uncertainty: str


class Cell(Record):
    hypothesis_id: str
    evidence_id: ID
    verdict: Literal["supports", "contradicts", "neutral", "unknown"]
    predicate: str


class Sensitivity(Record):
    omitted_source: Source | None = None
    omitted_evidence_id: ID | None = None
    lead_id: str | None
    outcome: Literal["stable", "changed", "inconclusive"]


class Usage(Record):
    calls: int = 0
    input_tokens: int | None = None
    output_tokens: int | None = None
    retries: int = 0
    elapsed_ms: int = 0


class Finding(Record):
    outcome: Literal["supported", "abstained"]
    hypotheses: list[Hypothesis]
    lead_id: str | None
    matrix: list[Cell]
    critical_ids: list[ID]
    contradictions: list[Cell]
    missing_checks: list[str]
    next_check: str | None
    sensitivity: list[Sensitivity]
    model_status: Literal[
        "ok",
        "unconfigured",
        "quota_exhausted",
        "timeout",
        "invalid_output",
        "unavailable",
    ]
    model_id: str
    usage: Usage
    summary: str
