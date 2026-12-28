"""Private Python boundary. Only M2 may construct this from authenticated records."""

from datetime import timedelta
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictFloat,
    StrictInt,
    field_validator,
    model_validator,
)

from intelligence.models import Time, Trace, dt

Ref = Annotated[str, Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}$")]
Slug = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")]
SHA = Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")]


class Record(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, allow_inf_nan=False, hide_input_in_errors=True
    )


class Scope(Record):
    workspace: Ref
    environment: Slug
    service: Slug
    dependency: Slug
    deployed_sha: SHA


class Receipt(Record):
    event_id: Ref
    transaction_id: Ref
    workflow: Slug
    workflow_version: Annotated[StrictInt, Field(ge=1, le=1000000)]
    sequence: Annotated[StrictInt, Field(ge=1, le=1000)]
    operation: Slug
    status: Literal["succeeded", "rejected", "timed_out"]
    occurred_at: Time
    evidence_ref: Annotated[
        str, Field(pattern=r"^[a-z][a-z0-9+.-]{0,31}://[A-Za-z0-9._/-]{1,256}$")
    ]

    @classmethod
    def from_event(cls, event):
        """Adapt an already authenticated backend.app.v2.contract.Event."""
        from intelligence.models import stamp

        return cls.model_validate(
            event.model_dump() | {"occurred_at": stamp(event.occurred_at)}
        )


class Observation(Scope):
    evidence_id: Ref
    observed_at: Time
    freshness: Literal["fresh", "stale", "unknown"]
    source: Literal[
        "deployment", "trace", "probe", "metric", "receipt", "log", "config", "registry"
    ]
    kind: Literal[
        "revision_changed",
        "call_failed",
        "call_ok",
        "dns_ok",
        "endpoints_ready",
        "auth_ok",
        "connection_refused",
        "error_percent",
        "event",
        "deployed_port",
        "intended_port",
        "log_error",
    ]
    trace_id: Trace | None = None
    value: StrictInt | StrictFloat | None = None
    event: Receipt | None = None
    # Accept a bounded redacted field for compatibility but never retain its contents.
    redacted: str | None = Field(
        default=None, exclude=True, repr=False, max_length=2048
    )

    @field_validator("redacted")
    @classmethod
    def discard(cls, value):
        return None

    @model_validator(mode="after")
    def valid(self):
        dt(self.observed_at)
        allowed = {
            "deployment": {"revision_changed"},
            "trace": {"call_failed", "call_ok", "connection_refused"},
            "probe": {"dns_ok", "endpoints_ready", "auth_ok"},
            "metric": {"error_percent"},
            "receipt": {"event"},
            "log": {"log_error"},
            "config": {"deployed_port"},
            "registry": {"intended_port"},
        }
        if self.kind not in allowed[self.source]:
            raise ValueError("Unexpected observation source")
        if self.source in {"trace", "receipt", "log"} and not self.trace_id:
            raise ValueError("Missing trace binding")
        if (self.event is not None) != (self.source == "receipt"):
            raise ValueError("Unexpected receipt")
        if self.event and self.event.occurred_at != self.observed_at:
            raise ValueError("Receipt time mismatch")
        if self.source in {"config", "registry"}:
            valid = type(self.value) == int and 1 <= self.value <= 65535
        elif self.source == "metric":
            valid = self.value is not None and 0 <= self.value <= 100
        elif self.source == "probe":
            valid = type(self.value) == int and self.value in (0, 1)
        else:
            valid = self.value is None
        if not valid:
            raise ValueError("Invalid observation value")
        return self


class Snapshot(Scope):
    incident_id: Ref
    trace_id: Trace
    as_of: Time
    observations: tuple[Observation, ...] = Field(max_length=256)

    @model_validator(mode="after")
    def scoped(self):
        dt(self.as_of)
        ids = set()
        events = set()
        contexts = set()
        for r in self.observations:
            if any(
                getattr(self, k) != getattr(r, k)
                for k in ("workspace", "environment", "service", "dependency")
            ):
                raise ValueError("Cross-scope evidence")
            if r.evidence_id in ids:
                raise ValueError("Duplicate evidence")
            ids.add(r.evidence_id)
            if r.event:
                e = r.event
                if e.event_id in events:
                    raise ValueError("Duplicate receipt")
                events.add(e.event_id)
                contexts.add((e.workflow, e.workflow_version, e.transaction_id))
        if len(contexts) > 1:
            raise ValueError("Mixed transactions")
        return self

    def exclusion(self, r):
        if r.deployed_sha != self.deployed_sha:
            return "revision_mismatch"
        if r.trace_id and r.trace_id != self.trace_id:
            return "other_trace"
        age = dt(self.as_of) - dt(r.observed_at)
        if r.freshness != "fresh" or not timedelta(0) <= age <= timedelta(minutes=5):
            return "stale_or_outside_window"
