"""Paired local development trials. Operator actions are separate from inference."""

import argparse
import asyncio
import csv
import hashlib
import json
import os
import secrets
from html import escape
from pathlib import Path
from uuid import UUID, uuid4

from dotenv import load_dotenv

from intelligence import engine, quota

from .predict import predict
from .suite import check, fingerprint, load, save


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def revision():
    return [
        digest(Path(engine.__file__).with_name(n + ".py"))
        for n in ["engine", "dna", "models", "quota"]
    ] + [digest(Path(__file__).with_name("predict.py"))]


def prepare_batch(root, model):
    from .phase3 import TARGETS, prepare

    root.mkdir(parents=True, exist_ok=False)
    (root / ".gitignore").write_text("*\n", encoding="ascii")
    packets = root / "packets"
    packets.mkdir()
    ids = {}
    failures = []
    labels = {}
    names = list(TARGETS)
    secrets.SystemRandom().shuffle(names)
    for name in names:
        folder = root / "captures" / uuid4().hex
        try:
            data, _ = prepare(folder, model, name)
            rows = check(data)
            key = data["run_id"]
            # Only the investigator's snapshot is used. The original journal stays local.
            payload = engine.context(rows, data["alerts"], data["limits"])
            (packets / (key + ".json")).write_text(payload, encoding="utf8")
            ids[key] = dict(
                path=folder.name,
                sha=fingerprint(data),
                packet=digest(packets / (key + ".json")),
            )
            labels[key] = name
        except Exception as exc:
            failures.append(
                dict(case=name, reason=type(exc).__name__, capture=folder.name)
            )
    save(root / "operator.json", dict(labels=labels, failed=failures))
    save(
        root / "plan.json",
        dict(
            model=model,
            revision=revision(),
            inputs=ids,
            operator_digest=digest(root / "operator.json"),
        ),
    )
    print(
        "Prepared",
        len(ids),
        "cases.",
        len(failures),
        "invalid captures. Zero Gemini calls.",
    )
    print("Batch:", root)
    print("Plan digest:", digest(root / "plan.json"))
    if failures:
        raise ValueError(
            "Invalid captures retained in operator.json. No comparison started."
        )
    return root


def inputs(root):
    plan = load(root / "plan.json")
    if len(plan["inputs"]) != 7 or plan["revision"] != revision():
        raise ValueError("Incomplete batch or changed engine version.")
    result = {}
    for key, spec in plan["inputs"].items():
        folder = root / "captures" / UUID(spec["path"]).hex
        data = load(folder / "input.json")
        if (
            str(UUID(key)) != key
            or key != data.get("run_id")
            or data["job"]["model_id"] != plan["model"]
            or fingerprint(data) != spec["sha"]
        ):
            raise ValueError("Input or model mismatch")
        packet = root / "packets" / (key + ".json")
        if digest(packet) != spec["packet"] or packet.read_text(
            encoding="utf8"
        ) != engine.context(check(data), data["alerts"], data["limits"]):
            raise ValueError("Evidence packet mismatch")
        result[key] = (folder, data)
    return plan, result


def read_pair(folder, data):
    path = folder / "predictions.jsonl"
    if not path.exists() and not (folder / "seal.json").exists():
        return None
    if (
        not (folder / "seal.json").exists()
        or not path.exists()
        or load(folder / "seal.json")["sha"] != digest(path)
    ):
        raise ValueError(
            "Unsealed or changed predictions. Preserve the batch for review."
        )
    records = [json.loads(line) for line in path.read_text().splitlines()]
    if sorted(r["arm"] for r in records) != ["baseline", "exibit"]:
        raise ValueError("Missing paired arm")
    for r in records:
        f = r.get("finding")
        if (
            r["fingerprint"] != fingerprint(data)
            or r["model_id"] != data["job"]["model_id"]
            or r["run_id"] != data["run_id"]
            or (f and (f["model_id"] != r["model_id"] or f["usage"]["calls"] > 1))
        ):
            raise ValueError("Unmatched pair")
    if records[0]["context_chars"] != records[1]["context_chars"]:
        raise ValueError("Different context lengths")
    return records


async def advance(root, count):
    plan, items = inputs(root)
    if os.getenv("GEMINI_MODEL") != plan["model"] or not os.getenv("GOOGLE_API_KEY"):
        raise ValueError("Set matching model and API key in .env")
    pending = [
        (folder, data)
        for folder, data in items.values()
        if read_pair(folder, data) is None
    ]
    for folder, data in pending[:count]:
        s = quota.status()
        if s["cooldown_seconds"] or any(
            s[k] is not None and s[k] < 2 for k in ["minute_left", "day_left"]
        ):
            print("Paused before next pair. Check evaluation.phase5 --status.")
            break
        path = folder / "predictions.jsonl"
        await predict(folder / "input.json", path)
        save(folder / "seal.json", dict(sha=digest(path)))
        records = read_pair(folder, data)
        if any(r.get("finding", {}).get("model_status") != "ok" for r in records):
            print("Model error retained. Paused before another pair.")
            break
    print(
        sum(read_pair(f, d) is not None for f, d in items.values()), "of 7 pairs saved."
    )


def results(root):
    from .phase3 import TARGETS
    from .phase7 import grade, summarize

    plan, items = inputs(root)
    pairs = {k: read_pair(f, d) for k, (f, d) in items.items()}
    if not all(pairs.values()):
        raise ValueError("Complete all seven pairs before scoring.")
    if plan["operator_digest"] != digest(root / "operator.json"):
        raise ValueError("Changed operator manifest")
    truth = load(root / "operator.json")
    if (
        truth["failed"]
        or set(truth["labels"]) != set(items)
        or sorted(truth["labels"].values()) != sorted(TARGETS)
    ):
        raise ValueError("Scenario coverage mismatch")
    records = []
    for k, arms in pairs.items():
        folder, data = items[k]
        for r in sorted(arms, key=lambda x: x["arm"]):
            entry = dict(
                run=k,
                arm=r["arm"],
                kind="Fresh local",
                finding=r.get("finding"),
                limits=data["limits"],
            )
            row = grade(entry, truth["labels"][k], check(data))
            row.update(
                wall_ms=r["elapsed_ms"],
                prediction_digest=digest(folder / "predictions.jsonl"),
            )
            records.append(row)
    totals = {
        a: summarize([x for x in records if x["arm"] == a])
        for a in ["baseline", "exibit"]
    }
    out = root / ("report-" + uuid4().hex)
    out.mkdir()
    save(
        out / "metrics.json",
        dict(model=plan["model"], summary=totals, attempts=records),
    )
    with (out / "attempts.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=records[0].keys())
        writer.writeheader()
        writer.writerows(records)
    html = (
        """<!DOCTYPE html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>EXHIBIT · Paired evaluation</title><style>body{margin:4% auto;width:94%;max-width:1100px;font:16px/1.5 system-ui;background:#f2f5fa;color:#152e46}header,section{padding:22px;margin-bottom:18px;border-radius:14px;background:white;overflow:auto}header{background:#10283b;color:white}header b{color:#82dfc7;letter-spacing:2px}table{width:100%;border-collapse:collapse;text-align:left}th,td{padding:10px;border-bottom:1px solid #d5dfe6}strong{color:#086855}.miss{color:#ac4016}small{color:#526477}</style><header><b>EXHIBIT / LOCAL DEVELOPMENT</b><h1>Paired investigation results</h1>Five fault cases and two abstention controls · """
        + escape(plan["model"])
        + "</header><section><table><tr><th>Method</th><th>Top 1</th><th>Top 3</th><th>Cited hits</th><th>Checks</th><th>Errors</th><th>Median ms</th></tr>"
    )
    for arm, t in totals.items():
        print(
            arm,
            "top-1",
            t["top1"],
            "/ 5, checks",
            t["checks"],
            "/ 7, errors",
            t["errors"],
        )
        html += (
            "<tr><td>"
            + arm
            + "</td>"
            + "".join(
                f"<td>{t[key]}/5</td>" for key in ["top1", "top3", "supported_hits"]
            )
            + f"<td>{t['checks']}/7</td><td>{t['errors']}</td><td>{t['median_ms']}</td></tr>"
        )
    html += "</table></section><section><table><tr><th>Case</th><th>Single-prompt Gemini</th><th>EXHIBIT</th></tr>"
    for a, b in zip(records[::2], records[1::2]):
        html += "<tr><td>" + escape(a["case"]) + "</td>"
        for r in (a, b):
            tag = "<strong>Pass" if r["passed"] else "<strong class=miss>Miss"
            html += (
                "<td>"
                + tag
                + "</strong> · "
                + escape(r["decision"])
                + "<br><small>"
                + escape(r["status"])
                + " · "
                + str(r["wall_ms"])
                + " ms wall time</small></td>"
            )
        html += "</tr>"
    html += "</table><p>Checks require supported correct diagnoses or appropriate abstentions. Errors count as misses. Median uses engine time where recorded. These local cases reuse known fault types. No independent production accuracy claim.</p></section></html>"
    (out / "index.html").write_text(html, encoding="utf8")
    print("Open", out / "index.html")
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("prepare").add_argument(
        "--approve-local", required=True, action="store_true"
    )
    for name in ["run", "status", "score"]:
        p = sub.add_parser(name)
        p.add_argument("batch", type=Path)
        if name == "run":
            p.add_argument("--pairs", type=int, choices=range(1, 8), default=1)
    args = parser.parse_args()
    load_dotenv(Path.cwd() / ".env")
    if args.action == "prepare":
        if not os.getenv("GEMINI_MODEL"):
            parser.error("Set GEMINI_MODEL")
        prepare_batch(
            Path("benchmarks") / ("batch-" + uuid4().hex), os.environ["GEMINI_MODEL"]
        )
    elif args.action == "run":
        asyncio.run(advance(args.batch, args.pairs))
    elif args.action == "score":
        results(args.batch)
    else:
        plan, items = inputs(args.batch)
        print(
            sum(read_pair(f, d) is not None for f, d in items.values()),
            "of 7 saved pairs.",
            plan["model"],
            "No model calls.",
        )
        print("Local ledger:", quota.status())


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, quota.BudgetError) as e:
        raise SystemExit(str(e)) from None
