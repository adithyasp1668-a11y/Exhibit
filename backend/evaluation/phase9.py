"""Post-benchmark trace review. No labels or model calls."""

import argparse
import json
from collections import Counter
from html import escape
from pathlib import Path
from uuid import uuid4

from intelligence.models import InvestigationInput
from intelligence.trace_paths import trace_paths

from .phase7b import check, digest, inputs, read_pair, save


def project(path, rows):
    visible = {
        (r.trace_id, r.span_id): (r.source_ref, r.service, r.observed_at) for r in rows
    }
    parents = {}
    for line in path.read_text(encoding="utf8").splitlines():
        e = json.loads(line)
        k = e["trace_id"], e["span_id"]
        if k not in visible:
            continue
        if k in parents or visible[k] != (e["event_id"], e["service"], e["started_at"]):
            raise ValueError("Journal link mismatch")
        parents[k] = e["parent_span_id"]
    return parents


def audit(root):
    plan, items = inputs(root)
    records = []
    for key, (folder, data) in items.items():
        if not read_pair(folder, data):
            raise ValueError("Incomplete original pair")
        rows = check(data)
        journal = folder / "journal.jsonl"
        result = trace_paths(
            InvestigationInput.model_validate(data["job"]),
            rows,
            data["limits"],
            project(journal, rows),
        )
        records.append(
            dict(
                run=key,
                packet=plan["inputs"][key]["packet"],
                journal_digest=digest(journal),
                **result,
            )
        )
    out = root / ("phase9-" + uuid4().hex)
    out.mkdir()
    save(out / "paths.json", dict(plan=digest(root / "plan.json"), records=records))
    html = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width, initial-scale=1"><title>EXHIBIT | Trace review</title>
<style>body{margin:5% auto;padding:0 4%;max-width:920px;font:16px/1.55 system-ui;color:#153449;background:#eff4f8}header,article{border-radius:16px;padding:22px;margin:16px 0;background:white}header{background:#102b40;color:white}small{color:#03766e;font-weight:bold}summary{cursor:pointer}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style>
<header>EXHIBIT &nbsp; / &nbsp; MEMBER 3<h1>Checkout trace review</h1>Arrows point from the observed operation to its caller. A failed chain shows linked errors. Latency context identifies callers without claiming that they breached a threshold. Parent links come from local journals after scoring.</header>"""
    counts = Counter()
    for rec in records:
        lines = []
        for p in rec["paths"]:
            lines.append(
                p["kind"] + " · " + p["fault_type"] + " · " + " → ".join(p["services"])
            )
            counts[p["kind"]] += 1
        if not lines:
            counts["no_path"] += 1
            lines = ["No attributed path"]
        print(rec["run"][:8], rec["reason"], " | ".join(lines).replace("→", "->"))
        html += (
            f"<article><small>{rec['run'][:8]} &nbsp; {rec['reason']}</small><h3>"
            + "<br>".join(map(escape, lines))
            + "</h3><details><summary>Inspect spans and citations</summary><pre>"
            + escape(json.dumps(rec, indent=2))
            + "</pre></details></article>"
        )
    (out / "index.html").write_text(html, encoding="utf8")
    print(dict(counts), "No Gemini calls. Open", out / "index.html")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("batch", type=Path)
    audit(parser.parse_args().batch)
