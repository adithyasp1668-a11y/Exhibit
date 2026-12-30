"""Operator-led local scenario coverage. Score only after recording decisions."""

import argparse
import copy
import random
from html import escape
from pathlib import Path
from uuid import uuid4

from intelligence.scenario_screen import evaluate

from .lab11 import capture
from .phase7b import digest, load, save

TARGETS = [
    "paymentservice unavailable",
    "shippingservice unavailable",
    "currencyservice unavailable",
    "paymentservice latency",
    "shippingservice latency",
    "checkoutservice bad_endpoint",
    "checkoutservice bad_endpoint",
    "shippingservice operation_rejected",
    "shippingservice operation_rejected",
    "checkoutservice bad_endpoint",
    "paymentservice latency",
    "",
]
CASES = {f"F{i:02}": s.split() or None for i, s in enumerate(TARGETS, 1)}
DERIVED = {"F09": ("F08", "trace"), "F10": ("F06", "log")}


def effect(case, p, events):
    ops = events["operations"]
    slow = [
        r["operation"]
        for r in p["rows"]
        if r["query"] == "journal_completed_duration" and r["value"] > 150
    ]
    if case in ("F04", "F05", "F11", "F12"):
        expected = [] if case == "F12" else ["ShipOrder" if case == "F05" else "Charge"]
        return (
            events["http"] == 201
            and slow == expected
            and (case != "F11" or any(r["source"] == "release" for r in p["rows"]))
        )
    if events["http"] != 502:
        return False
    if case in ("F06", "F07"):
        return any(
            r["source"] == "configuration"
            and r["operation"] == ("Charge" if case == "F06" else "GetQuote")
            for r in p["rows"]
        ) and all(op != "Charge" for op, _ in ops)
    if case == "F08":
        return ops[-2:] == [["Charge", 201], ["ShipOrder", 422]]
    return ops[-1] == [
        {"F01": "Charge", "F02": "GetQuote", "F03": "Convert"}[case],
        503,
    ]


def run(out):
    out.mkdir(parents=True, exist_ok=False)
    (out / ".gitignore").write_text("*\n")
    cases = [k for k in CASES if k not in DERIVED]
    random.SystemRandom().shuffle(cases)
    packets = {}
    truth = {}
    for case in cases:
        p, events = capture(case)
        packets[case] = p
        truth[case] = dict(valid=effect(case, p, events), events=events)
    for case, (base, source) in DERIVED.items():
        p = copy.deepcopy(packets[base])
        p["id"] = str(uuid4())
        p["rows"] = [r for r in p["rows"] if r["source"] != source]
        packets[case] = p
        truth[case] = dict(
            valid=truth[base]["valid"] and len(p["rows"]) < len(packets[base]["rows"]),
            base=base,
            removed=source,
        )
    predictions = {}
    for p in packets.values():
        path = out / (p["id"] + ".json")
        save(path, p)
        predictions[p["id"]] = dict(packet=digest(path), **evaluate(load(path)))
    save(out / "predictions.json", predictions)
    seal = digest(out / "predictions.json")
    records = []
    for case, target in CASES.items():
        key = packets[case]["id"]
        pred = predictions[key]
        status = (
            "INVALID"
            if not truth[case]["valid"]
            else "PASS"
            if pred["lead"] == target and bool(pred["citations"]) == bool(target)
            else "REVIEW"
        )
        label = " / ".join(pred["lead"] or ["Abstained"])
        kind = (
            "withheld"
            if case in DERIVED
            else "control"
            if case == "F12"
            else "release overlap"
            if case == "F11"
            else "local fault"
        )
        records.append(
            dict(
                case=case,
                kind=kind,
                run=key,
                status=status,
                decision=label,
                expected=target,
                **truth[case],
            )
        )
        print(case, kind, status, label)
    save(out / "results.json", dict(prediction_digest=seal, records=records))
    rows = "".join(
        "<tr>"
        + "".join(
            "<td>" + escape(r[k]) + "</td>"
            for k in ("case", "kind", "status", "decision")
        )
        + "</tr>"
        for r in records
    )
    (out / "index.html").write_text(
        """<!doctype html><meta charset=utf-8><title>EXHIBIT | Scenario review</title><style>body{font:16px/1.6 system-ui;max-width:860px;margin:5% auto;color:#163248;background:#f2f6fa}table{width:100%;background:white;border-collapse:collapse}td,th{padding:10px;text-align:left;border-bottom:1px solid #dee8ee}th{background:#123149;color:white}</style>EXHIBIT / MEMBER 3<h1>Local fault scenarios</h1><p>HTTP measurements and Fault DNA predicates. Withheld cases reuse earlier captures. No Gemini calls. Invalid captures require review.</p><table><tr><th>ID</th><th>Group</th><th>Check</th><th>Screen result</th></tr>"""
        + rows
        + "</table>",
        encoding="utf8",
    )
    print(
        sum(r["status"] == "PASS" for r in records),
        "of 12 checks passed. No Gemini calls. Open",
        out / "index.html",
    )
    return records


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--approve-local", action="store_true", required=True)
    parser.parse_args()
    if any(
        r["status"] != "PASS" for r in run(Path("runs") / ("phase11-" + uuid4().hex))
    ):
        raise SystemExit(1)
