"""Writes the published contract from the code. Run `python -m app.v2.publish` in backend/ after changing contract.py."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Type

from fastapi import FastAPI
from pydantic import BaseModel
from pydantic.json_schema import models_json_schema

from . import api, contract, executor, sandbox

FOLDER = Path(__file__).resolve().parents[3] / "docs" / "contracts"
OPENAPI, SAMPLES = FOLDER / "v2-openapi.json", FOLDER / "v2-samples"


def samples() -> Dict[str, Type[BaseModel]]:
    """Each file in v2-samples and the model it has to match."""
    return {
        "source-event.json": contract.Event, "source-observation.json": contract.Observation,
        "source-observation-after-fix.json": contract.Observation, "source-observation-probe.json": contract.Observation,
        "investigator-job.json": contract.Job, "investigator-report.json": contract.Report,
        "web-incident.json": contract.IncidentDetail, "web-incident-monitoring.json": contract.IncidentDetail,
        "web-transaction.json": contract.TransactionDetail, "web-service-snapshots.json": contract.SnapshotList,
        "web-review-request.json": contract.Review, "web-plan-request.json": contract.PlanIn, "web-plan.json": contract.PlanOut,
        "web-approval-request.json": contract.Decision, "web-execute-request.json": contract.Execution,
        "web-plan-verified.json": contract.PlanOut, "web-error-409.json": contract.Problem, "web-error-422.json": contract.Problem,
        "executor-preview-request.json": executor.Ordered, "executor-preview-response.json": executor.Preview,
        "executor-execute-request.json": executor.Signed, "executor-operation.json": executor.Operation,
    }


def schema() -> Dict[str, Any]:
    app = FastAPI(title="Exhibit V2 API", version="2.0")
    for router in (api.intake, api.reading, api.deciding, api.monitoring, api.managing):
        app.include_router(router)
    found = app.openapi()
    # Two parties are not reached through this API, but build against the same file.
    theirs = [contract.Job, contract.Report, executor.Ordered, executor.Signed, executor.Preview, executor.Operation,
              contract.Fingerprint, contract.MemoryMatch, sandbox.Scenarios, sandbox.ExperimentOrder, sandbox.ExperimentState]
    _, extra = models_json_schema([(model, "validation") for model in theirs], ref_template="#/components/schemas/{model}")
    for name, model in extra["$defs"].items():
        found["components"]["schemas"].setdefault(name, model)
    return found


if __name__ == "__main__":
    OPENAPI.write_text(json.dumps(schema(), indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(f"Wrote {OPENAPI}")
