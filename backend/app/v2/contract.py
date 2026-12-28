"""What a customer sends: a versioned workflow file and the events that follow it."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Any, List, Literal, Union

import yaml
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictInt, ValidationError, field_validator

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
        ".".join(str(part) for part in error["loc"] if part != "body") + ": " + error["msg"] for error in errors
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
