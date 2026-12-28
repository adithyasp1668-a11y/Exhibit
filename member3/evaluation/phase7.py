"""Retrospective scoring only. No inference, network or fault injection."""

import argparse
import csv
import hashlib
import json
from collections import defaultdict
from html import escape
from pathlib import Path
from statistics import median
from uuid import uuid4

from intelligence import Finding
from intelligence.dna import verdict

from .phase3 import TARGETS
from .phase4 import collect
from .suite import check, fingerprint, load, save


def grade(entry, name, rows):
    raw = entry["finding"]
    f = Finding.model_validate(raw) if raw else None
    status = f.model_status if f else "failed"
    ok = status == "ok"
    by_id = {r.evidence_id: r for r in rows}
    target = TARGETS.get(name)
    category = (
        "withheld"
        if name in ("missing", "ambiguous")
        else "healthy"
        if name == "healthy"
        else "fault"
    )
    hs = f.hypotheses if ok else []
    pairs = [(h.service, h.fault_type) for h in hs]
    h = next((x for x in hs if x.hypothesis_id == f.lead_id), None)
    if ok and (
        (h is None) != (f.outcome == "abstained")
        or (h is None and f.lead_id is not None)
    ):
        raise ValueError("Invalid lead")
    decision = (
        " / ".join((h.service, h.fault_type))
        if h
        else "Abstained"
        if ok
        else "No decision"
    )
    cited = supported = None
    if h:
        cited = bool(h.supporting_ids) and set(h.supporting_ids) <= by_id.keys()
        supported = cited and all(
            verdict(h, by_id[k], entry["limits"]) == "supports"
            for k in h.supporting_ids
        )
    exact = bool(h and (h.service, h.fault_type) == target) if target else None
    abstain = ok and h is None
    passed = bool(exact and supported) if target else abstain
    u = f.usage if f else None
    return dict(
        run=entry["run"],
        arm=entry["arm"],
        kind=entry["kind"],
        model=f.model_id if f else None,
        case=name,
        category=category,
        expected=" / ".join(target) if target else "Abstain",
        decision=decision,
        status=status,
        top1=exact,
        top3=target in pairs[:3] if target else None,
        abstained=abstain,
        cited=cited,
        supported=supported,
        passed=passed,
        elapsed_ms=u.elapsed_ms if u else None,
        calls=u.calls if u else None,
        retries=u.retries if u else None,
        input_tokens=u.input_tokens if u else None,
        output_tokens=u.output_tokens if u else None,
        cost=None,
    )


def summarize(items):
    faults = [r for r in items if r["category"] == "fault"]

    def med(group):
        values = [x["elapsed_ms"] for x in group if x["elapsed_ms"] is not None]
        return median(values) if values else None

    return dict(
        attempts=len(items),
        faults=len(faults),
        top1=sum(x["top1"] for x in faults),
        top3=sum(x["top3"] for x in faults),
        supported_hits=sum(x["passed"] for x in faults),
        checks=sum(x["passed"] for x in items),
        controls=sum(x["category"] == "healthy" for x in items),
        withheld=sum(x["category"] == "withheld" for x in items),
        abstentions=sum(x["abstained"] for x in items),
        errors=sum(x["status"] != "ok" for x in items),
        unsupported=sum(x["supported"] is False for x in items),
        median_ms=med(items),
        median_supported_hit_ms=med([x for x in faults if x["passed"]]),
        known_tokens=sum(
            (x["input_tokens"] or 0) + (x["output_tokens"] or 0) for x in items
        ),
        unknown_usage=sum(
            x["input_tokens"] is None or x["output_tokens"] is None for x in items
        ),
    )


def verify(folder, name, digest):
    data = load(folder / "input.json")
    rows = check(data)
    if digest is not None:
        raw = (folder / "predictions.jsonl").read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("Prediction digest mismatch")
        arms = [json.loads(line) for line in raw.splitlines()]
        if (
            sorted(a["arm"] for a in arms) != ["baseline", "exibit"]
            or any(
                a["model_id"] != data["job"]["model_id"]
                or a["fingerprint"] != fingerprint(data)
                or a["run_id"] != data["run_id"]
                for a in arms
            )
            or len({a["context_chars"] for a in arms}) != 1
        ):
            raise ValueError("Unmatched comparison")
    else:
        if load(folder / "capture_status.json")["valid"] is not True:
            raise ValueError("Invalid capture")
        if name != "ambiguous" and data != load(folder / "bundle.json"):
            raise ValueError("Capture mismatch")
    if name not in TARGETS and name != "missing":
        raise ValueError("Unknown case")
    return rows


def build(root, manifest):
    entries, skips = collect(root)
    report = []
    issues = list(skips)
    others = [e["run"] for e in entries if e["original"] not in manifest]
    for key, (name, digest) in manifest.items():
        folder = (root / key).resolve()
        try:
            if not folder.is_relative_to(root.resolve()):
                raise ValueError("Invalid folder")
            rows = verify(folder, name, digest)
            local = [e for e in entries if e["original"] == key]
            first = [e for e in local if e["kind"] != "Replay"]
            if sorted(e["arm"] for e in first) != (
                ["baseline", "exibit"] if digest else ["exibit"]
            ):
                raise ValueError("Missing or duplicate original")
            report.extend([grade(e, name, rows) for e in local])
        except (OSError, ValueError, KeyError, TypeError) as err:
            issues.append(
                [key, str(err) if type(err) == ValueError else type(err).__name__]
            )
    groups = defaultdict(list)
    for item in report:
        groups[item["kind"] + " / " + item["arm"]].append(item)
    totals = {k: summarize(v) for k, v in sorted(groups.items())} if not issues else {}
    out = root / ("phase7-" + str(uuid4()))
    out.mkdir()
    save(
        out / "metrics.json",
        dict(summary=totals, issues=issues, unmapped=others, attempts=report),
    )
    with (out / "attempts.csv").open("w", encoding="utf-8-sig", newline="") as file:
        if report:
            writer = csv.DictWriter(file, fieldnames=report[0].keys())
            writer.writeheader()
            writer.writerows(report)
    html = """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>EXHIBIT | Benchmark review</title><style>body{background:#eef3f6;font:15px/1.5 system-ui;color:#18364a;width:94%;max-width:1150px;margin:3% auto}header,section{background:white;border-radius:15px;padding:23px;margin:16px 0;overflow:auto}header{background:#10283b;color:white}header b{color:#86e2cd;letter-spacing:2px}h1{margin:6px 0}table{width:100%;border-collapse:collapse}th,td{padding:11px;text-align:left;border-bottom:1px solid #dae6ee}th{font-size:13px}strong{color:#04715e}.warn{color:#a44114}summary{cursor:pointer}</style><header><b>EXHIBIT / LOCAL LAB</b><h1>Investigation benchmarks</h1>Historical results · single-prompt Gemini baseline · offline scoring</header>"""
    if issues:
        html += "<section><h2>Totals withheld</h2>" + escape(str(issues)) + "</section>"
    else:
        html += "<section><h2>Results by attempt type</h2><table><tr><th>Group</th><th>Checks met</th><th>Top 1</th><th>Top 3</th><th>Cited hits</th><th>Errors</th><th>Median ms</th></tr>"
        for k, t in totals.items():
            print(
                k,
                "checks",
                t["checks"],
                "/",
                t["attempts"],
                "fault top-1",
                t["top1"],
                "/",
                t["faults"],
                "errors",
                t["errors"],
            )
            html += (
                "<tr><td>"
                + escape(k)
                + "</td><td>"
                + str(t["checks"])
                + "/"
                + str(t["attempts"])
                + "</td>"
                + "".join(
                    "<td>"
                    + (str(t[m]) + "/" + str(t["faults"]) if t["faults"] else "—")
                    + "</td>"
                    for m in ("top1", "top3", "supported_hits")
                )
                + f"<td>{t['errors']}</td><td>{t['median_ms']}</td></tr>"
            )
        html += "</table><p>Only comparison rows share a baseline. Top 1 and top 3 count fault trials only. Checks include abstention controls and require direct evidence for a correct lead. Provider errors count as misses. Replays are separate. Times cover engine execution.</p></section>"
    for group, items in sorted(groups.items()):
        html += (
            "<section><h2>"
            + escape(group)
            + "</h2><table><tr><th>Case</th><th>Decision</th><th>Model status</th><th>Citation support</th><th>Check</th><th>ms</th></tr>"
        )
        for x in items:
            html += (
                "<tr><td>"
                + escape(x["case"])
                + "</td><td>"
                + escape(x["decision"])
                + "</td><td>"
                + escape(x["status"])
                + "</td><td>"
                + {None: "—", True: "Supported", False: "Review"}[x["supported"]]
                + "</td><td>"
                + (
                    "<strong>Pass</strong>"
                    if x["passed"]
                    else '<strong class="warn">Miss</strong>'
                )
                + "</td><td>"
                + str(x["elapsed_ms"])
                + "</td></tr>"
            )
        html += "</table></section>"
    html += f"<p>{len(others)} unmapped attempts. Local journal results only. No external comparator or production accuracy claim.</p></html>"
    (out / "index.html").write_text(html, encoding="utf8")
    print(
        len(report),
        "mapped attempts,",
        len(others),
        "unmapped,",
        len(issues),
        "issues. No Gemini calls.",
    )
    print("Open", out / "index.html")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--manifest", type=Path, default=Path(__file__).with_name("phase7_cases.json")
    )
    args = parser.parse_args()
    build(Path("runs"), load(args.manifest))
