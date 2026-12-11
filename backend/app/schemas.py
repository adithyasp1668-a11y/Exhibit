from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class AlertIn(BaseModel):
    alert_name: str = Field(..., min_length=1)
    service: str = Field(..., min_length=1)
    metric: str = Field(default="http_request_duration_p95_ms")
    threshold: str = Field(default="> 250ms")
    observed_value: str = Field(default="threshold exceeded")
    firing_time: Optional[str] = None
    severity: str = Field(default="critical")
    summary: Optional[str] = None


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


class ProposedAction(BaseModel):
    id: str
    description: str
    command: Optional[str] = None
    status: Literal["none", "pending", "dry_run_ready", "approved", "blocked"] = "none"
    dry_run_output: Optional[str] = None
    block_reason: Optional[str] = None


class ReviewIn(BaseModel):
    decision: Literal["accept", "correct", "reject"]
    reason: str = Field(default="")
    corrected_cause: Optional[CorrectedCause] = None


class ReviewEntry(BaseModel):
    decision: Literal["accept", "correct", "reject"]
    reason: str
    corrected_cause: Optional[CorrectedCause] = None
    reviewer: str = "oncall-engineer"
    timestamp: str


class ToolLogEntry(BaseModel):
    step: int
    tool: str
    args: Dict[str, Any] = Field(default_factory=dict)
    duration_ms: int = 0
    summary: str
    exhibits: List[str] = Field(default_factory=list)


class InvestigationMetrics(BaseModel):
    time_to_diagnosis_s: float = 0.0
    tokens_total: int = 0
    cost_usd: float = 0.0
    tool_calls: int = 0
    retries: int = 0
    model: str = ""


class Incident(BaseModel):
    id: str
    alert_name: str
    service: str
    metric: str
    threshold: str
    observed_value: str
    firing_time: str
    status: Literal["new", "investigating", "diagnosed", "confirmed", "rejected", "failed"] = "new"
    severity: str = "critical"
    summary: str
    metrics: Optional[InvestigationMetrics] = None
    tool_log: List[ToolLogEntry] = Field(default_factory=list)
    causes: List[Cause] = Field(default_factory=list)
    unknowns: List[str] = Field(default_factory=list)
    proposed_action: Optional[ProposedAction] = None
    reviews: List[ReviewEntry] = Field(default_factory=list)
    error: Optional[str] = None


# Structured output schema for Gemini final diagnosis
class GeminiClaimOut(BaseModel):
    text: str
    exhibits: List[str] = Field(default_factory=list)


class GeminiCauseOut(BaseModel):
    rank: int
    service: str
    cause_type: str
    summary: str
    confidence: float
    claims: List[GeminiClaimOut] = Field(default_factory=list)


class GeminiActionOut(BaseModel):
    description: str
    command: Optional[str] = None


class GeminiDiagnosisOut(BaseModel):
    causes: List[GeminiCauseOut] = Field(default_factory=list)
    unknowns: List[str] = Field(default_factory=list)
    proposed_action: Optional[GeminiActionOut] = None
