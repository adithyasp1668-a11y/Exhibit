"""Local review of saved findings. No provider, labels or executor."""

import argparse
import json
from collections import Counter
from html import escape
from pathlib import Path
from uuid import uuid4

from intelligence.models import InvestigationInput
from intelligence.recovery_review import review
from intelligence.trace_paths import trace_paths

from .phase7b import check, digest, inputs, load, read_pair, save
from .phase9 import project


def build(root, report):
    plan, items = inputs(root)
    old = load(report / "paths.json")
    if old["plan"] != digest(root / "plan.json") or len(old["records"]) != len(items):
        raise ValueError("Wrong Phase 9 batch")
    previous = {r["run"]: r for r in old["records"]}
    records = []
    for key, (folder, data) in items.items():
        pair = read_pair(folder, data)
        if not pair:
            raise ValueError("Missing predictions")
        raw = next(p.get("finding") for p in pair if p["arm"] == "exibit")
        rows = check(data)
        journal = folder / "journal.jsonl"
        graph = trace_paths(
            InvestigationInput.model_validate(data["job"]),
            rows,
            data["limits"],
            project(journal, rows),
        )
        before = digest(journal)
        if previous.get(key) != dict(
            run=key,
            packet=plan["inputs"][key]["packet"],
            journal_digest=before,
            **graph,
        ):
            raise ValueError(
                "Changed journal or Phase 9 record. Preserve the original for review."
            )
        events = (
            []
            if graph["reason"] not in {"eligible", "no_direct_fault"}
            else [
                json.loads(line)
                for line in journal.read_text(encoding="utf8").splitlines()
            ]
        )
        if before != digest(journal):
            raise ValueError("Journal changed during review")
        row = review(data, graph, raw, events)
        records.append(row)
        print(key[:8], row["state"], row["review"])
    out = root / ("phase10-" + uuid4().hex)
    out.mkdir()
    save(
        out / "review.json",
        dict(
            plan=old["plan"],
            source=digest(report / "paths.json"),
            mode="historical advisory only",
            records=records,
        ),
    )
    html = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width, initial-scale=1"><title>EXHIBIT | Recovery review</title><style>body{background:#edf3f6;color:#143046;font:16px/1.55 system-ui;max-width:900px;margin:4% auto;padding:0 4%}header,article{background:white;padding:24px;border-radius:16px;margin:16px 0}header{background:#102b40;color:white}small{color:#076965}pre{white-space:pre-wrap;overflow-wrap:anywhere}summary{cursor:pointer}</style><header>EXHIBIT / MEMBER 3<h1>Transaction recovery review</h1>Historical lab evidence only. No changes authorized. Never repeat payment. Reconcile current state before any recovery.</header>"""
    for r in sorted(records, key=lambda x: x["review"] != "shipment_review"):
        h = r["diagnosis"]
        html += f"<article><small>{r['run'][:8]} · {r['state']}</small><h2>{r['review'].replace('_', ' ').capitalize()}</h2>"
        if h:
            html += (
                "<b>"
                + escape(" → ".join(h["path"]) + " · " + h["fault"])
                + "</b><p>"
                + escape(h["check"])
                + "</p>"
            )
        else:
            html += "<p>No corroborated AI diagnosis.</p>"
        html += (
            "<p>"
            + escape(r["advice"])
            + "</p><ol>"
            + "".join("<li>" + escape(s) + "</li>" for s in r.get("prerequisites", []))
            + "</ol><details><summary>Verification and evidence</summary><pre>"
            + escape(json.dumps(r, indent=2))
            + "</pre></details></article>"
        )
    (out / "index.html").write_text(html, encoding="utf8")
    print(dict(Counter(r["state"] for r in records)))
    print("No model calls or transaction changes. Open", out / "index.html")
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("batch", type=Path)
    p.add_argument("phase9", type=Path)
    args = p.parse_args()
    build(args.batch, args.phase9)
