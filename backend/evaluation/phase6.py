"""Offline review of local journal snapshots. No model, payment or cluster access."""

import json
from collections import Counter, defaultdict
from html import escape
from pathlib import Path
from uuid import uuid4

from intelligence.recovery_advice import advise

from .suite import load, save


def scan(root):
    groups = defaultdict(list)
    skipped = []
    for path in sorted(root.rglob("journal.jsonl")):
        folder = path.parent
        name = folder.relative_to(root).as_posix()
        try:
            src = folder / "input.json"
            data = load(src if src.exists() else folder / "bundle.json")
            if any(r["excerpt"] == "Outcome only" for r in data["rows"]):
                skipped.append(dict(run=name, reason="Withheld evidence control"))
                continue
            events = [json.loads(x) for x in path.read_text().splitlines()]
            item = advise(data, events)
            groups[item["transaction_id"]].append((name, item, events))
        except (KeyError, ValueError, TypeError, OSError, AttributeError) as exc:
            skipped.append(dict(run=name, reason=type(exc).__name__))
    output = []
    for tx, items in groups.items():
        _, first, events = items[0]
        if any(record != first or history != events for _, record, history in items):
            first.update(
                state="manual_review",
                risk="critical",
                advice="Conflicting snapshots for this transaction. Reconcile before any action.",
                evidence_ids=[],
            )
        output.append(dict(**first, runs=[name for name, _, _ in items]))
    return sorted(
        output, key=lambda x: ["critical", "high", "review", "low"].index(x["risk"])
    ), skipped


def build(root):
    records, skipped = scan(root)
    if not records and not skipped:
        raise ValueError("No local journals found. Run from your Solo folder.")
    out = root / ("phase6-" + str(uuid4()))
    out.mkdir()
    counts = Counter(r["state"] for r in records)
    save(
        out / "advice.json",
        dict(
            scope="historical_solo_only",
            counts=dict(counts),
            transactions=records,
            excluded=skipped,
        ),
    )
    html = """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>EXHIBIT · Transaction review</title>
 <style>body{margin:4% auto;max-width:950px;width:92%;background:#f1f5f8;font:16px/1.5 system-ui;color:#183047}header,section,details{padding:20px;background:white;margin-bottom:14px;border-radius:15px}header{background:#112c42;color:white}header b{color:#8de6ce;letter-spacing:2px}h1{margin:8px 0}summary{cursor:pointer}code{overflow-wrap:anywhere}strong{color:#096555}details.high,details.critical{border-left:6px solid #c9522b}small{color:#485e74}</style>
 <header><b>EXHIBIT &nbsp; / &nbsp; MEMBER 3</b><h1>Transaction review</h1>Historical sandbox evidence only. Never repeat a payment. No changes authorized.</header><section>"""
    for key in ["incomplete", "manual_review", "no_receipt_observed", "confirmed"]:
        print(key, counts[key])
        html += f"<strong>{counts[key]}</strong> {key.replace('_', ' ')} &nbsp; "
    html += f"<p>{len(skipped)} excluded journals. No currency amounts recorded. Current order state requires M2 verification.</p></section>"
    for r in records:
        html += f"""<details class="{r["risk"]}" {"open" if r["risk"] in ("critical", "high") else ""}><summary><b>{r["state"].replace("_", " ").title()}</b> · {r["risk"]} · {escape(r["transaction_id"][:8])}</summary><p>{escape(r["advice"])}</p><small>Run · {escape(", ".join(r["runs"]))}<br>Trace · {escape(r["trace_id"])}<br>Evidence IDs</small><br><code>{"<br>".join(map(escape, r["evidence_ids"]))}</code></details>"""
    for item in skipped:
        html += (
            "<p>Excluded · "
            + escape(item["run"])
            + " · "
            + escape(item["reason"])
            + "</p>"
        )
    (out / "index.html").write_text(html + "</html>", encoding="utf8")
    print(
        len(records),
        "unique sandbox transactions,",
        len(skipped),
        "excluded journals. No Gemini calls or transaction changes.",
    )
    print("Open", out / "index.html")
    return out


if __name__ == "__main__":
    build(Path("runs"))
