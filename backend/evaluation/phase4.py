"""Build an offline, read-only index from retained local investigation records."""

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from intelligence import Finding
from intelligence.dna import propagation

from .suite import check, fingerprint, load


def graph(rows, folder):
    """Only join selected evidence. Never restore metadata from a withheld record."""
    journal = folder / "journal.jsonl"
    events = (
        {e["event_id"]: e for e in map(json.loads, journal.read_text().splitlines())}
        if journal.exists()
        else {}
    )
    nodes = {}
    spans = {}
    timeline = []
    for r in sorted(rows, key=lambda x: x.observed_at or "Z"):
        item = r.model_dump(exclude={"excerpt", "source_ref"})
        m = re.fullmatch(
            r"(Charge|GetQuote|ShipOrder|PlaceOrder) HTTP ([1-5][0-9]{2})", r.excerpt
        )
        item["operation"] = m[1] if m else None
        item["http"] = int(m[2]) if m else None
        timeline.append(item)
        node = nodes.setdefault(
            r.service,
            dict(id=r.service, data=dict(label=r.service, evidence_ids=[], errors=0)),
        )
        node["data"]["evidence_ids"].append(r.evidence_id)
        ev = events.get(r.source_ref)
        if not m or not ev or r.source != "journal" or r.status != "ok":
            continue
        if (r.service, r.trace_id, r.span_id, m[1], int(m[2])) != (
            ev["service"],
            ev["trace_id"],
            ev["span_id"],
            ev["operation"],
            ev["http_status"],
        ):
            raise ValueError("Journal mismatch")
        key = (r.trace_id, r.span_id)
        if key not in spans:
            failed = int(m[2]) >= 400
            node["data"]["errors"] += int(failed)
            spans[key] = dict(
                trace_id=r.trace_id,
                span_id=r.span_id,
                parent_span_id=ev["parent_span_id"],
                service=r.service,
                operation=m[1],
                status="error" if failed else "ok",
                evidence_id=r.evidence_id,
            )
    links = {}
    for s in spans.values():
        parent = spans.get((s["trace_id"], s["parent_span_id"]))
        if not parent or parent["service"] == s["service"]:
            continue
        a, b = parent["service"], s["service"]
        edge = links.setdefault(
            (a, b),
            dict(
                id=a + "-" + b,
                source=a,
                target=b,
                data=dict(operations=[], failed_calls=0),
            ),
        )
        edge["data"]["operations"].append(s["operation"])
        edge["data"]["failed_calls"] += int(s["status"] == "error")
    children = {b for a, b in links}
    levels = {}
    for node in nodes.values():
        depth = int(node["id"] in children)
        node["position"] = dict(x=depth * 320, y=levels.get(depth, 0) * 110)
        levels[depth] = levels.get(depth, 0) + 1
    paths = [
        p
        for name in nodes
        for p in propagation(list(spans.values()), name)
        if len(p["services"]) > 1
    ]
    return dict(
        nodes=list(nodes.values()), edges=list(links.values()), failed_paths=paths
    ), timeline


def collect(root):
    entries = []
    rejected = []
    bundles = {}
    folders = sorted(
        {f.parent for name in ("input.json", "bundle.json") for f in root.rglob(name)}
    )
    for folder in folders:
        try:
            src = folder / "input.json"
            data = load(src if src.exists() else folder / "bundle.json")
            rows = check(data)
            g, t = graph(rows, folder)
            bundles[fingerprint(data)] = (folder, data, g, t)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            rejected.append([str(folder.relative_to(root)), type(exc).__name__])

    def add(path, arm, source, raw, kind, error=None):
        folder, data, g, t = source
        f = Finding.model_validate(raw) if raw else None
        if f:
            refs = set(f.critical_ids) | {c.evidence_id for c in f.matrix}
            for h in f.hypotheses:
                refs.update(h.supporting_ids + h.contradicting_ids)
            refs.update(
                x.omitted_evidence_id for x in f.sensitivity if x.omitted_evidence_id
            )
            if (
                not refs <= {r["evidence_id"] for r in t}
                or f.model_id != data["job"]["model_id"]
            ):
                raise ValueError("Foreign reference")
        entries.append(
            dict(
                run=path.parent.relative_to(root).as_posix(),
                arm=arm,
                kind=kind,
                original=folder.relative_to(root).as_posix(),
                incident=data["job"]["incident_id"],
                version=data["job"]["evidence_version"],
                limits=data["limits"],
                saved=datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat(
                    timespec="seconds"
                ),
                graph=g,
                rows=t,
                finding=f.model_dump() if f else None,
                error=error,
            )
        )

    for path in sorted(
        list(root.rglob("finding.json")) + list(root.rglob("predictions.jsonl"))
    ):
        folder = path.parent
        try:
            meta = next(
                (
                    folder / n
                    for n in ("attempt.json", "changes.json")
                    if (folder / n).exists()
                ),
                None,
            )
            if meta:
                pointer = load(meta)
                source = bundles[pointer["input_fingerprint"]]
                if "original" in pointer and pointer["original"] != source[0].name:
                    raise ValueError("Different parent")
                if (
                    "original_digest" in pointer
                    and hashlib.sha256(
                        (source[0] / "predictions.jsonl").read_bytes()
                    ).hexdigest()
                    != pointer["original_digest"]
                ):
                    raise ValueError("Changed parent")
                add(path, "exibit", source, load(path), "Replay")
            elif path.suffix == ".jsonl":
                raw = path.read_bytes()
                seal = folder.parent / "digests.json"
                if (
                    seal.exists()
                    and load(seal)[folder.name] != hashlib.sha256(raw).hexdigest()
                ):
                    raise ValueError("Changed comparison")
                for line in raw.splitlines():
                    rec = json.loads(line)
                    source = bundles[rec["fingerprint"]]
                    if rec["run_id"] != source[1]["run_id"] or rec["arm"] not in (
                        "baseline",
                        "exibit",
                    ):
                        raise ValueError("Unmatched run")
                    add(
                        path,
                        rec["arm"],
                        source,
                        rec.get("finding"),
                        "Comparison",
                        None if rec.get("finding") else "Failed attempt",
                    )
            else:
                source = next(v for v in bundles.values() if v[0] == folder)
                add(path, "exibit", source, load(path), "Original")
        except (OSError, ValueError, TypeError, KeyError, StopIteration) as exc:
            rejected.append([str(folder.relative_to(root)), type(exc).__name__])
    return sorted(entries, key=lambda x: x["saved"], reverse=True), rejected


def build(root):
    cases, skips = collect(root)
    if not cases:
        raise ValueError(
            "No matched findings. Run from the Solo folder with saved runs."
        )
    out = root / ("phase4-" + str(uuid4()))
    out.mkdir()
    data = json.dumps(cases, ensure_ascii=True, allow_nan=False).replace("<", "\\u003c")
    template = Path(__file__).with_name("phase4.html").read_text(encoding="utf8")
    (out / "index.html").write_text(
        template.replace("__CASES__", data), encoding="utf8"
    )
    export = [
        {k: c[k] for k in ("run", "incident", "version", "arm", "kind", "graph")}
        for c in cases
    ]
    (out / "graphs.json").write_text(json.dumps(export, indent=2))
    (out / "skipped.json").write_text(json.dumps(skips, indent=2))
    print(len(cases), "attempts indexed,", len(skips), "skipped. No model calls.")
    print("Open", out / "index.html")
    return out


if __name__ == "__main__":
    build(Path("runs"))
