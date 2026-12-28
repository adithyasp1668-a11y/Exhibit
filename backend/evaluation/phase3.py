"""Operator-only local scenarios. Scoring labels never enter the AI request."""

import argparse
import asyncio
import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv

from intelligence import Finding, InvestigationInput, investigate
from intelligence.dna import verdict
from intelligence.models import stamp

from .predict import predict
from .suite import capture, check, fingerprint, inspect_lab, report, save

TARGETS = {
    "payment-down": ("paymentservice", "unavailable"),
    "slow-payment": ("paymentservice", "latency"),
    "slow-shipping": ("shippingservice", "latency"),
    "bad-route": ("checkoutservice", "bad_endpoint"),
    "ambiguous": None,
    "healthy": None,
    "rejection": ("shippingservice", "operation_rejected"),
}


def prepare(folder, model, name):
    data = capture(
        folder,
        model,
        6000 if name == "rejection" else 1000,
        experiment="payment-down" if name == "ambiguous" else name,
    )
    state = inspect_lab(folder, data)
    journal = [
        json.loads(line) for line in (folder / "journal.jsonl").read_text().splitlines()
    ]
    events = [entry["event"] for entry in journal]
    if name in ("payment-down", "ambiguous"):
        valid = (
            "NOT_READY" in events
            and "CHECKOUT_FAILED" in events
            and not state["receipts"]
        )
    elif name == "bad-route":
        valid = "ENDPOINT_MISMATCH" in events and not any(
            x["operation"] == "Charge" for x in journal
        )
    elif name == "rejection":
        valid = state["receipts"] == state["rejections"] == 1 and not state["shipments"]
    else:
        slow = [
            e["service"]
            for e in journal
            if e["operation"] in ("Charge", "ShipOrder") and e["duration_ms"] > 150
        ]
        valid = state["confirmations"] == 1 and slow == (
            [TARGETS[name][0]] if TARGETS[name] else []
        )
    if name == "ambiguous":
        data["rows"] = [r for r in data["rows"] if r["query"] == "request_failed"]
        for row in data["rows"]:
            row.update(
                evidence_version=2, evidence_id=str(uuid4()), excerpt="Outcome only"
            )
        data["job"].update(
            evidence_ids=[r["evidence_id"] for r in data["rows"]], evidence_version=2
        )
        data["run_id"] = str(uuid4())
        state["coverage"] = (
            "Direct readiness, routing and HTTP metadata withheld. Only request outcomes are visible to the investigator."
        )
    save(folder / "input.json", data)
    save(folder / "observed.json", state)
    save(folder / "capture_status.json", dict(valid=valid))
    if not valid:
        raise ValueError(
            "Trial invalid. Effect or control could not be verified. Capture retained."
        )
    return data, state


def grade(f, rows, limits, target):
    if not f or f.model_status != "ok":
        return "ERROR"
    lead = next((h for h in f.hypotheses if h.hypothesis_id == f.lead_id), None)
    if target is None:
        return "PASS" if f.outcome == "abstained" and not f.lead_id else "REVIEW"
    if not lead or (lead.service, lead.fault_type) != target:
        return "REVIEW"
    ids = {r.evidence_id for r in rows if verdict(lead, r, limits) == "supports"}
    return (
        "PASS" if lead.supporting_ids and set(lead.supporting_ids) <= ids else "REVIEW"
    )


async def trial(folder, model, name, mode):
    data, state = prepare(folder, model, name)
    rows = check(data)
    for row in rows:
        if row.query.startswith("journal_"):
            print(row.service, row.query, row.value, row.unit)
    if mode == "capture":
        report(folder, rows, None, state)
        return True

    async def progress(event):
        print(event["step"], event["status"])

    if mode == "compare":
        path = folder / "predictions.jsonl"
        await predict(folder / "input.json", path)
        records = [json.loads(x) for x in path.read_text().splitlines()]
        if sorted(r["arm"] for r in records) != ["baseline", "exibit"] or any(
            r["fingerprint"] != fingerprint(data) for r in records
        ):
            raise ValueError("Unmatched comparison")
    else:
        job = InvestigationInput.model_validate(data["job"]).model_copy(
            update={"deadline_at": stamp(datetime.now(UTC) + timedelta(seconds=45))}
        )
        f = await investigate(
            job, rows, progress, alerts=data["alerts"], limits=data["limits"]
        )
        save(folder / "finding.json", f.model_dump())
        records = [dict(arm="exibit", finding=f.model_dump())]
    scores = {}
    for record in records:
        f = Finding.model_validate(record["finding"]) if "finding" in record else None
        score = grade(f, rows, data["limits"], TARGETS[name])
        arm = record["arm"]
        scores[arm] = score
        lead = (
            next((h for h in f.hypotheses if h.hypothesis_id == f.lead_id), None)
            if f
            else None
        )
        print(
            arm,
            score,
            f.model_status if f else "error",
            lead.service + " / " + lead.fault_type if lead else "No lead",
        )
        if arm == "exibit":
            report(folder, rows, f, state)
    save(folder / "scores.json", scores)
    return scores["exibit"] == "PASS"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=TARGETS)
    parser.add_argument("--approve-local", action="store_true", required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--ai", action="store_true")
    mode.add_argument("--compare", action="store_true")
    args = parser.parse_args()
    load_dotenv(Path.cwd() / ".env")
    model = os.getenv("GEMINI_MODEL")
    if not model or ((args.ai or args.compare) and not os.getenv("GOOGLE_API_KEY")):
        parser.error("Check private .env settings")
    folder = Path("runs") / ("phase3-" + str(uuid4()))
    print("Run:", folder)
    passed = asyncio.run(
        trial(
            folder,
            model,
            args.scenario,
            "ai" if args.ai else "compare" if args.compare else "capture",
        )
    )
    print("Open", folder / "review.html")
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
