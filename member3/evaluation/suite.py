"""Local matched comparison. Predictions receive only normalized observation bundles."""

import argparse
import asyncio
import hashlib
import json
import os
from html import escape
from pathlib import Path
from uuid import UUID, uuid4

from dotenv import load_dotenv

from intelligence import Evidence, Finding, InvestigationInput
from intelligence.dna import validate, verdict

from .predict import predict
from .solo import capture, inspect_lab, report, save, without_shipping


def load(path):
    return json.loads(path.read_text(encoding="utf8"))


def fingerprint(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def check(data):
    job = InvestigationInput.model_validate(data["job"])
    rows = [Evidence.model_validate(r) for r in data["rows"]]
    validate(job, rows)
    if set(job.evidence_ids) != {r.evidence_id for r in rows}:
        raise ValueError("Incomplete snapshot")
    return rows


def assess(name, rec, rows):
    f = Finding.model_validate(rec["finding"]) if "finding" in rec else None
    status = f.model_status if f else rec.get("error", "failed")
    h = (
        next((x for x in f.hypotheses if x.hypothesis_id == f.lead_id), None)
        if f
        else None
    )
    outcome = "No decision" if status != "ok" else "Abstained"
    evidence = "No lead"
    passed = False
    if status == "ok":
        if h:
            outcome = h.service + " / " + h.fault_type
            matching = [r for r in rows if r.evidence_id in h.supporting_ids]
            valid = bool(matching) and {r.evidence_id for r in matching} == set(
                h.supporting_ids
            )
            supported = valid and all(verdict(h, r, {}) == "supports" for r in matching)
            evidence = "Supported" if supported else "Review citations"
            passed = (
                name == "rejection"
                and (h.service, h.fault_type)
                == ("shippingservice", "operation_rejected")
                and supported
            )
        else:
            passed = (
                name != "rejection" and f.lead_id is None and f.outcome == "abstained"
            )
    return dict(
        case=name,
        arm=rec["arm"],
        decision=outcome,
        status=status,
        citations=evidence,
        passed=passed,
        elapsed_ms=rec["elapsed_ms"],
        usage=f.usage.model_dump() if f else {},
    )


def render(root, results, model):
    html = """<!DOCTYPE html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>EXHIBIT | Local comparison</title>
 <style>body{background:#f3f5f8;color:#17263b;margin:5% auto;width:92%;max-width:1130px;font:16px/1.5 system-ui}header{background:#10263d;color:white;border-radius:16px;padding:26px}h1{margin:8px 0}header small{color:#79dbcc;letter-spacing:2px}section{overflow:auto;background:white;border-radius:12px;margin:20px 0;padding:20px}table{border-collapse:collapse;width:100%;text-align:left;font-size:14px}td,th{padding:12px;border-bottom:1px solid #dfe6ee}a,.pass{color:#006754}strong{color:#ac3916}p{max-width:84ch}button{padding:7px 12px;border:1px solid #abbccd;border-radius:5px;background:white;cursor:pointer}button:focus{outline:2px solid teal}</style>
 <header><small>EXHIBIT &nbsp; / &nbsp; LOCAL LAB</small><h1>Checkout investigation</h1>"""
    html += (
        escape(model)
        + " · "
        + str(sum(r["passed"] for r in results))
        + " of 6 checks met</header>"
    )
    html += """<p>Both methods receive the same evidence per case. Healthy and withheld cases require abstention. A rejection needs a shipping rejection diagnosis backed by its cited records. A provider failure never passes.</p>
 <button onclick="filterRows(false)">All attempts</button> <button onclick="filterRows(true)">Needs review</button>
 <section><table><thead><tr><th>Evidence</th><th>Method</th><th>Decision</th><th>Citations</th><th>Time</th><th>Tokens in / out</th><th>Check</th></tr></thead><tbody>"""
    for r in results:
        u = r["usage"]
        label = {"healthy": "Healthy", "missing": "Withheld", "rejection": "Rejected"}[
            r["case"]
        ]
        rowclass = "pass" if r["passed"] else "review"
        html += f"""<tr class="{rowclass}"><td><a href="{r["case"]}/review.html">{label}</a></td><td>{"EXHIBIT" if r["arm"] == "exibit" else "Gemini only"}</td><td>{escape(r["decision"])}<br><small>{escape(r["status"])}</small></td><td>{r["citations"]}</td><td>{r["elapsed_ms"]} ms</td><td>{u.get("input_tokens") or "—"} / {u.get("output_tokens") or "—"}</td><td><strong class="{rowclass}">{"Pass" if r["passed"] else "Review"}</strong></td></tr>"""
    html += """</tbody></table></section><p>Open a case to inspect the EXHIBIT evidence matrix. Both raw responses are in that case's predictions.jsonl. Times measure replay, excluding checkout. This small local exercise uses a single journal source. It does not measure production accuracy.</p>
 <script>function filterRows(on){document.querySelectorAll('tbody tr.pass').forEach(row=>row.hidden=on)}</script></html>"""
    (root / "index.html").write_text(html, encoding="utf8")


async def suite(root, model, prior=None):
    root.mkdir(parents=True, exist_ok=False)
    if prior:
        healthy = load(prior / "bundle.json")
        (root / "healthy").mkdir()
        if healthy["job"]["model_id"] != model:
            raise ValueError("Model changed. Omit --healthy-run for fresh evidence.")
    else:
        healthy = capture(root / "healthy", model, 1000)
    check(healthy)
    hs = inspect_lab(prior or root / "healthy", healthy)
    if (hs["receipts"], hs["shipments"], hs["confirmations"]) != (1, 1, 1) or any(
        r["value"] != 0 for r in healthy["rows"]
    ):
        raise ValueError("Healthy control not verified")
    rejected = capture(root / "rejection", model, 6000)
    rs = inspect_lab(root / "rejection", rejected)
    if (rs["receipts"], rs["shipments"], rs["confirmations"], rs["rejections"]) != (
        1,
        0,
        0,
        1,
    ):
        raise ValueError("Local rejection not verified")
    (root / "missing").mkdir()
    missing = without_shipping(rejected)
    cases = {
        "healthy": (healthy, hs),
        "rejection": (rejected, rs),
        "missing": (missing, inspect_lab(root / "rejection", missing)),
    }
    seals = {}
    for name, (data, state) in cases.items():
        check(data)
        folder = root / name
        save(folder / "input.json", data)
        save(folder / "observed.json", state)
        out = folder / "predictions.jsonl"
        print("Comparing", name, flush=True)
        await predict(folder / "input.json", out)
        seals[name] = hashlib.sha256(out.read_bytes()).hexdigest()
    save(root / "digests.json", seals)
    results = []
    for name, (data, state) in cases.items():
        folder = root / name
        out = folder / "predictions.jsonl"
        if hashlib.sha256(out.read_bytes()).hexdigest() != seals[name]:
            raise ValueError("Predictions changed")
        records = [json.loads(x) for x in out.read_text().splitlines()]
        if sorted(r["arm"] for r in records) != ["baseline", "exibit"]:
            raise ValueError("Unmatched arms")
        rows = check(data)
        for rec in sorted(records, key=lambda r: r["arm"]):
            if (
                rec["fingerprint"] != fingerprint(data)
                or rec["model_id"] != model
                or rec["run_id"] != data["run_id"]
            ):
                raise ValueError("Unmatched evidence")
            results.append(assess(name, rec, rows))
            if rec["arm"] == "exibit":
                report(
                    folder,
                    rows,
                    Finding.model_validate(rec["finding"])
                    if "finding" in rec
                    else None,
                    state,
                )
    save(root / "results.json", results)
    render(root, results, model)
    for r in results:
        print(
            r["case"],
            r["arm"],
            r["status"],
            r["decision"],
            "PASS" if r["passed"] else "REVIEW",
        )
    print("Open", root / "index.html")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--approve-local",
        required=True,
        action="store_true",
        help="Authorize isolated local sandbox purchases",
    )
    parser.add_argument(
        "--compare",
        required=True,
        action="store_true",
        help="Authorize up to six Gemini calls",
    )
    parser.add_argument("--healthy-run", type=UUID)
    args = parser.parse_args()
    load_dotenv(Path.cwd() / ".env")
    if not os.getenv("GOOGLE_API_KEY") or not os.getenv("GEMINI_MODEL"):
        parser.error("Check your private .env settings")
    root = Path("runs") / ("comparison-" + str(uuid4()))
    results = asyncio.run(
        suite(
            root,
            os.environ["GEMINI_MODEL"],
            Path("runs") / str(args.healthy_run) if args.healthy_run else None,
        )
    )
    if not all(x["passed"] for x in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
