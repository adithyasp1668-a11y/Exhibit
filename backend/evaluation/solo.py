"""Local operator CLI. Only the frozen evidence bundle goes into prediction."""

import argparse
import asyncio
import json
import os
from datetime import UTC, datetime, timedelta
from html import escape
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv

from intelligence import Evidence, InvestigationInput, investigate
from intelligence.dna import propagation, validate
from intelligence.models import stamp

from .local_lab import capture
from .predict import predict


def save(path, obj):
    with path.open("x", encoding="utf8") as f:
        json.dump(obj, f, indent=2)


def without_shipping(bundle):
    data = json.loads(json.dumps(bundle))
    data["run_id"] = str(uuid4())
    data["rows"] = [r for r in data["rows"] if r["service"] != "shippingservice"]
    data["job"].update(
        job_id=str(uuid4()), evidence_ids=[r["evidence_id"] for r in data["rows"]]
    )
    return data


def inspect_lab(folder, data):
    by_ref = {r["source_ref"]: r for r in data["rows"]}
    entries = [
        json.loads(x) for x in (folder / "journal.jsonl").read_text().splitlines()
    ]
    spans = [
        dict(x, evidence_id=by_ref[x["event_id"]]["evidence_id"])
        for x in entries
        if x["event_id"] in by_ref
    ]
    for x in spans:
        print(x["service"], x["operation"], "HTTP", x["http_status"])
    events = [s["event"] for s in spans]
    state = dict(
        receipts=events.count("PAYMENT_SUCCEEDED"),
        shipments=events.count("SHIPPING_SUCCEEDED"),
        confirmations=events.count("ORDER_CONFIRMED"),
        rejections=events.count("SHIPPING_REJECTED"),
    )
    if not any(s["service"] == "shippingservice" for s in spans):
        state.update(
            shipments=None,
            rejections=None,
            coverage="Shipping evidence withheld. Shipment and rejection unknown.",
        )
    state["failed_paths"] = [
        p for p in propagation(spans, "shippingservice") if len(p["services"]) > 1
    ]
    return state


def report(folder, rows, result, state):
    def e(x):
        return escape(str(x))

    html = """<!DOCTYPE html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>EXHIBIT case review</title>
 <style>body{font:16px/1.5 system-ui;color:#162944;background:#f1f5f9;max-width:980px;margin:auto;padding:4%}section{padding:20px;margin:16px 0;background:white;border-radius:12px;overflow:auto}h1{font-size:32px}h2{font-size:20px}a,b{color:#00655f}pre{white-space:pre-wrap;overflow-wrap:anywhere}article{border-top:1px solid #ddd;padding:12px}article:target{background:#fff1be}small{overflow-wrap:anywhere}</style>
 <b>EXHIBIT &nbsp; / &nbsp; MEMBER 3</b><h1>Investigation review</h1>"""
    html += (
        "<section><b>"
        + ("Local sandbox" if state is not None else "Frozen evidence replay")
        + "</b>"
    )
    if state is not None:
        html += "<pre>" + e(json.dumps(state, indent=2)) + "</pre>"
    if result:
        html += (
            "<h2>"
            + e(result.outcome)
            + " · "
            + e(result.model_status)
            + "</h2>"
            + e(result.summary)
            + "<p>"
            + e(result.model_id)
            + " · "
            + e(result.usage.elapsed_ms)
            + " ms</p>"
        )
        for h in result.hypotheses:
            html += (
                "<h2>"
                + e(h.hypothesis_id + " · " + h.service + " / " + h.fault_type)
                + "</h2>"
                + e(h.rationale)
            )
            for c in result.matrix:
                if c.hypothesis_id == h.hypothesis_id:
                    html += f'<p><a href="#{c.evidence_id}">{e(c.verdict)}</a> {e(c.predicate)}</p>'
        html += "<h2>Critical records</h2>" + " ".join(
            f'<a href="#{i}">{i}</a>' for i in result.critical_ids
        )
        html += (
            "<h2>Missing checks and sensitivity</h2><pre>"
            + e(
                json.dumps(
                    {
                        k: result.model_dump()[k]
                        for k in (
                            "missing_checks",
                            "next_check",
                            "sensitivity",
                            "usage",
                        )
                    },
                    indent=2,
                )
            )
            + "</pre>"
        )
    else:
        html += "<p>Evidence capture only. No AI diagnosis requested.</p>"
    html += "</section><section><h2>Evidence · UTC</h2>"
    for r in rows:
        html += f'<article id="{r.evidence_id}"><b>{e(r.service)} · {e(r.query)}</b><br>{e(r.observed_at)} · {e(r.status)} · {e(r.value)} {e(r.unit)}<br>{e(r.excerpt)}<br><small>{e(r.evidence_id)} · {e(r.source_ref)}</small></article>'
    (folder / "review.html").write_text(html + "</section></html>", encoding="utf8")


async def main():
    load_dotenv(Path.cwd() / ".env")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--lab", choices=["healthy", "rejection", "missing"])
    group.add_argument("--bundle", type=Path)
    parser.add_argument("--approve-local", action="store_true")
    ai = parser.add_mutually_exclusive_group()
    ai.add_argument("--ai", action="store_true")
    ai.add_argument("--compare", action="store_true")
    args = parser.parse_args()
    folder = Path("runs") / str(uuid4())
    model = os.getenv("GEMINI_MODEL")
    if args.lab and not model:
        parser.error("Set GEMINI_MODEL in .env")
    if args.ai or args.compare:
        if not os.getenv("GOOGLE_API_KEY"):
            parser.error("Missing GOOGLE_API_KEY in .env")
    state = None
    if args.lab:
        if not args.approve_local:
            parser.error("Review the lab description before passing --approve-local")
        data = capture(folder, model, 1000 if args.lab == "healthy" else 6000)
        if args.lab == "missing":
            data = without_shipping(data)
            save(folder / "withheld.json", data)
        state = inspect_lab(folder, data)
        save(folder / "observed.json", state)
    else:
        data = json.loads(args.bundle.read_text(encoding="utf8"))
        folder.mkdir(parents=True)
    job = InvestigationInput.model_validate(data["job"])
    rows = [Evidence.model_validate(x) for x in data["rows"]]
    validate(job, rows)
    if set(job.evidence_ids) != {r.evidence_id for r in rows}:
        parser.error("Snapshot ID mismatch")
    if (args.ai or args.compare) and job.model_id != model:
        parser.error("Match GEMINI_MODEL to the frozen job model")
    save(folder / "input.json", data)
    print("Run:", folder)
    result = None
    if args.ai:

        async def progress(event):
            print(event["step"], event["status"])
            with (folder / "events.jsonl").open("a") as f:
                f.write(json.dumps(event) + "\n")

        job = job.model_copy(
            update={
                "deadline_at": stamp(datetime.now(UTC) + timedelta(seconds=45)),
                "max_calls": min(job.max_calls, 1),
            }
        )
        result = await investigate(
            job, rows, progress, alerts=data["alerts"], limits=data.get("limits", {})
        )
        save(folder / "finding.json", result.model_dump())
    failed_arm = False
    if args.compare:
        out = folder / "predictions.jsonl"
        await predict(folder / "input.json", out)
        from intelligence import Finding

        for line in out.read_text().splitlines():
            rec = json.loads(line)
            failed_arm |= rec.get("finding", {}).get("model_status") != "ok"
            print(
                rec["arm"], rec.get("finding", {}).get("model_status", rec.get("error"))
            )
            if rec["arm"] == "exibit" and "finding" in rec:
                result = Finding.model_validate(rec["finding"])
    if result:
        print(result.model_status, result.outcome, result.summary)
    report(folder, rows, result, state)
    print("Open", folder / "review.html")
    if (args.ai or args.compare) and (
        failed_arm or not result or result.model_status != "ok"
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
