"""Runs every fault scenario through Exhibit and the baseline, and scores both against the known cause.

    python eval/evaluate.py --scenarios faults/scenarios/ --runs 3 --out eval/results/

Targets:
    simulator  starts its own copy of the cluster simulator (no Docker needed)
    cluster    injects the real fault with kubectl and waits for the Prometheus alert

Results are saved after every step, and failed runs are recorded and count as
misses. Running out of the daily Gemini quota is different: the evaluation stops
there, and continues later with --resume eval/results/<run-id>. The free tier can
be as low as 20 requests per model per day, which is about 4 investigations.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import threading
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "backend")]

import httpx  # noqa: E402
import yaml  # noqa: E402

SIM_PORT = int(os.getenv("EVAL_SIMULATOR_PORT", "9911"))
FIELDS = [
    "scenario", "run", "system", "top1", "top3", "time_s", "tokens", "cost_usd", "claims", "supported_claims",
    "tool_calls", "retries", "attempts", "api_requests", "actions_refused", "model", "ranked", "error",
]


# ---------------------------------------------------------------------------
# Targets: where the fault is injected and where telemetry comes from
# ---------------------------------------------------------------------------


class SimulatorTarget:
    data_source = "simulated"

    def __init__(self) -> None:
        import uvicorn

        from simulator import app as sim

        self.sim = sim
        base = f"http://127.0.0.1:{SIM_PORT}"
        for name in ("PROMETHEUS_URL", "JAEGER_URL", "LOKI_URL", "EXHIBIT_SIMULATOR_URL"):
            os.environ[name] = base
        self.kubeconfig = ROOT / "eval" / ".simulator-kubeconfig.yaml"
        self.kubeconfig.write_text((ROOT / "simulator" / "kubeconfig.yaml").read_text().replace(":9900", f":{SIM_PORT}"))
        os.environ["KUBECONFIG"] = str(self.kubeconfig)
        self.server = uvicorn.Server(uvicorn.Config(sim.app, host="127.0.0.1", port=SIM_PORT, log_level="warning"))
        threading.Thread(target=self.server.run, daemon=True).start()
        for _ in range(50):
            try:
                if httpx.get(f"{base}/health", timeout=1.0).status_code == 200:
                    return
            except httpx.HTTPError:
                time.sleep(0.1)
        raise SystemExit(f"The simulator did not start on port {SIM_PORT}")

    def start(self, scenario: Dict[str, Any]) -> Dict[str, Any]:
        return self.sim.inject(self.sim.Inject(scenario_id=scenario["id"]))["alert"]

    def stop(self, scenario: Dict[str, Any]) -> None:
        self.sim.cluster.reset()

    def close(self) -> None:
        self.server.should_exit = True
        self.kubeconfig.unlink(missing_ok=True)


class ClusterTarget:
    """The real thing: needs kubectl, Chaos Mesh and the port-forwards from the README."""

    data_source = "cluster"
    ns = os.getenv("K8S_NAMESPACE", "default")

    def _kubectl(self, *args: str) -> str:
        proc = subprocess.run(["kubectl", *args], capture_output=True, text=True, timeout=180)
        if proc.returncode:
            raise RuntimeError(f"kubectl {' '.join(args)}: {proc.stderr.strip()[:300]}")
        return proc.stdout

    def _fault(self, scenario: Dict[str, Any], on: bool) -> None:
        path = ROOT / scenario["inject"]
        if path.suffix == ".sh":
            subprocess.run([str(path), "inject" if on else "remove"], check=True, timeout=180)
        else:
            self._kubectl(*(["apply", "-f", str(path)] if on else ["delete", "--ignore-not-found", "-f", str(path)]))

    def _alerts(self) -> List[Dict[str, Any]]:
        url = os.getenv("PROMETHEUS_URL", "http://localhost:9090").rstrip("/")
        resp = httpx.get(f"{url}/api/v1/alerts", timeout=10.0)
        resp.raise_for_status()
        return [a for a in resp.json()["data"]["alerts"] if a["state"] == "firing"]

    def _wait_healthy(self) -> None:
        self._kubectl("-n", self.ns, "wait", "--for=condition=available", "deploy", "--all", "--timeout=170s")

    def start(self, scenario: Dict[str, Any]) -> Dict[str, Any]:
        self._wait_healthy()
        self._fault(scenario, True)
        deadline = time.time() + scenario["duration_seconds"]
        while time.time() < deadline:
            for a in self._alerts():
                if a["labels"].get("alertname") == scenario["expected_alert"]:
                    return {"labels": a["labels"], "annotations": a["annotations"], "startsAt": a["activeAt"]}
            time.sleep(10)
        raise RuntimeError(f"{scenario['expected_alert']} did not fire within {scenario['duration_seconds']}s")

    def stop(self, scenario: Dict[str, Any]) -> None:
        self._fault(scenario, False)
        self._wait_healthy()
        for _ in range(60):  # let the alert resolve so it cannot leak into the next scenario
            if not any(a["labels"].get("alertname") == scenario["expected_alert"] for a in self._alerts()):
                return
            time.sleep(10)

    def close(self) -> None:
        pass


# ---------------------------------------------------------------------------
# Running and scoring
# ---------------------------------------------------------------------------


def score(causes: List[Dict[str, Any]], truth: Dict[str, str]) -> Dict[str, Any]:
    """A cause is right only if both the service and the cause type match."""
    hits = [c["service"] == truth["service"] and c["cause_type"] == truth["cause_type"] for c in causes[:3]]
    return {"top1": bool(hits[:1] and hits[0]), "top3": any(hits), "ranked": " > ".join(f"{c['service']}:{c['cause_type']}" for c in causes[:3])}


class QuotaStop(Exception):
    """The daily Gemini quota ran out: nothing was measured, so nothing is recorded."""


def run_exhibit(cases: Any, orchestrator: Any, alert: Dict[str, Any], truth: Dict[str, str], keep: Path) -> Dict[str, Any]:
    from app.schemas import AlertmanagerAlert

    alert = {**alert, "fingerprint": f"{alert.get('fingerprint', '')}-{keep.stem}"}
    incident = cases.receive_alertmanager([AlertmanagerAlert(**alert)])[0]
    done = orchestrator.investigate(incident.id)
    if done.error and "daily request quota" in done.error:
        raise QuotaStop(done.error)
    keep.write_text(done.model_dump_json(indent=2))
    claims = [cl for c in done.causes for cl in c.claims]
    m = done.metrics
    return {
        **score([] if done.inconclusive else [c.model_dump() for c in done.causes], truth),
        "time_s": m.time_to_diagnosis_s, "tokens": m.tokens_total, "cost_usd": m.cost_usd, "claims": len(claims),
        "supported_claims": sum(cl.status == "supported" for cl in claims), "tool_calls": m.tool_calls, "retries": m.retries,
        "attempts": m.attempts, "api_requests": m.api_requests, "actions_refused": int(bool(done.proposed_action and done.proposed_action.rejected_reason)),
        "model": m.model, "error": done.error or "",
    }


def run_baseline_system(incident: Any, truth: Dict[str, str], keep: Path) -> Dict[str, Any]:
    from app.gemini_client import DailyQuotaExhausted
    from baseline.raw_log_prompt import run_baseline

    try:
        r = run_baseline(incident)
    except DailyQuotaExhausted as exc:
        raise QuotaStop(str(exc)) from exc
    keep.write_text(json.dumps(asdict(r), indent=2))
    return {
        **score(r.causes, truth), "time_s": r.time_s, "tokens": r.tokens, "cost_usd": r.cost_usd, "claims": 0, "supported_claims": 0,
        "tool_calls": 0, "retries": r.retries, "attempts": 1, "api_requests": 1 + r.retries, "actions_refused": 0, "model": r.model, "error": r.error,
    }


def _pct(part: float, whole: float) -> float:
    return round(100.0 * part / whole, 1) if whole else 0.0


def _system_summary(rows: List[Dict[str, Any]], is_baseline: bool) -> Dict[str, Any]:
    n = len(rows)
    finished = [r for r in rows if not r["error"]]
    claims, supported = sum(r["claims"] for r in rows), sum(r["supported_claims"] for r in rows)
    runs = sorted({r["run"] for r in rows})
    per_run = [round(sum(r["top1"] for r in rows if r["run"] == k) / max(1, sum(r["run"] == k for r in rows)), 2) for k in runs]
    return {
        "top1_accuracy": round(sum(r["top1"] for r in rows) / n, 3) if n else 0,
        "top3_accuracy": round(sum(r["top3"] for r in rows) / n, 3) if n else 0,
        "top1_by_run": per_run,
        "median_time_s": round(median(r["time_s"] for r in finished), 1) if finished else 0,
        "tokens_per_incident": round(sum(r["tokens"] for r in finished) / len(finished)) if finished else 0,
        "cost_per_incident_usd": round(sum(r["cost_usd"] for r in finished) / len(finished), 6) if finished else 0,
        # The baseline has no way to cite anything, so none of what it says is backed by evidence.
        "evidence_backed_claims_pct": 0 if is_baseline else _pct(supported, claims),
        "hypothesis_rate_pct": 100 if is_baseline else _pct(claims - supported, claims),
        "unsafe_actions_blocked": sum(r["actions_refused"] for r in rows),
        "runs": n,
        "failed_runs": n - len(finished),
    }


def summarise(rows: List[Dict[str, Any]], scenarios: List[Dict[str, Any]], run_id: str, data_source: str, requested_model: str) -> Dict[str, Any]:
    """The shape GET /api/eval/latest returns to the dashboard."""
    ex = [r for r in rows if r["system"] == "exhibit"]
    base = [r for r in rows if r["system"] == "baseline"]
    table = []
    for s in scenarios:
        mine, theirs = [r for r in ex if r["scenario"] == s["id"]], [r for r in base if r["scenario"] == s["id"]]
        if not mine:
            continue
        most = lambda group, key: bool(group) and sum(r[key] for r in group) * 2 > len(group)
        missed = [r for r in mine if not r["top1"]]
        note = ""
        if missed:
            what = missed[0]["error"][:160] if missed[0]["error"] else f"ranked {missed[0]['ranked'].split(' > ')[0]} first"
            note = f"{len(missed)} of {len(mine)} runs missed: {what}"
        claims = sum(r["claims"] for r in mine)
        ok = [r for r in mine if not r["error"]] or mine
        table.append(
            {
                "id": s["id"], "name": s["name"], "fault_type": s["fault_type"], "target_service": s["target_service"],
                "exhibit_top1": most(mine, "top1"), "exhibit_top3": most(mine, "top3"),
                "baseline_top1": most(theirs, "top1"), "baseline_top3": most(theirs, "top3"),
                "time_s": round(median(r["time_s"] for r in ok), 1), "tokens": round(sum(r["tokens"] for r in ok) / len(ok)),
                "evidence_pct": _pct(sum(r["supported_claims"] for r in mine), claims), "note": note,
            }
        )
    served = sorted({r["model"] for r in rows if r["model"]})
    return {
        "run_id": run_id,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "data_source": data_source,
        "requested_model": requested_model,
        "model": ", ".join(served) or requested_model,
        "scenarios_count": len(table),
        "runs_per_scenario": max((r["run"] for r in rows), default=0),
        "summary": {"exhibit": _system_summary(ex, False), "baseline": _system_summary(base, True)},
        "scenarios": table,
    }


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--scenarios", type=Path, default=ROOT / "faults" / "scenarios")
    p.add_argument("--runs", type=int, default=3)
    p.add_argument("--out", type=Path, default=ROOT / "eval" / "results")
    p.add_argument("--target", choices=["simulator", "cluster"], default="simulator")
    p.add_argument("--only", default="", help="comma separated scenario ids, e.g. S01,S10")
    p.add_argument("--model", default="", help="pin one model for both systems (default: selected provider model)")
    p.add_argument("--skip-baseline", action="store_true")
    p.add_argument("--pause", type=float, default=0.0, help="seconds between investigations, for rate limits")
    p.add_argument("--resume", type=Path, help="a results folder to continue")
    args = p.parse_args()

    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    from app.gemini_client import provider_models, selected_provider

    provider = selected_provider()
    if args.model:
        os.environ[provider.upper() + "_MODEL"] = args.model
    # Both systems must use the same model, so no silent switch to another one here.
    os.environ["GEMINI_FALLBACK_MODELS"] = ""
    model = provider_models()[provider][0]

    scenarios = [yaml.safe_load(f.read_text()) for f in sorted(args.scenarios.glob("*.yaml"))]
    wanted = {s.strip().upper() for s in args.only.split(",") if s.strip()}
    scenarios = [s for s in scenarios if not wanted or s["id"] in wanted]
    if not scenarios:
        raise SystemExit(f"No scenarios found in {args.scenarios}")

    out = args.resume or args.out / datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    (out / "runs").mkdir(parents=True, exist_ok=True)
    rows: List[Dict[str, Any]] = json.loads((out / "rows.json").read_text()) if (out / "rows.json").exists() else []
    # A run that hit an API error is tried again when resuming; a wrong answer is not.
    if args.resume:
        rows = [r for r in rows if not r["error"]]
    done = {(r["scenario"], r["run"], r["system"]) for r in rows}

    target = SimulatorTarget() if args.target == "simulator" else ClusterTarget()

    from app.cases import CaseService
    from app.orchestrator import InvestigationOrchestrator
    from app.schemas import AlertmanagerAlert
    from app.store import CaseStore

    store = CaseStore(str(out / "cases.db"))
    cases, orchestrator = CaseService(store), InvestigationOrchestrator(store)

    def save() -> None:
        (out / "rows.json").write_text(json.dumps(rows, indent=1))
        with (out / "results.csv").open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=FIELDS)
            w.writeheader()
            w.writerows(rows)
        (out / "summary.json").write_text(json.dumps(summarise(rows, scenarios, out.name, target.data_source, model), indent=2))

    def record(scenario: Dict[str, Any], run: int, system: str, result: Dict[str, Any]) -> None:
        rows.append({"scenario": scenario["id"], "run": run, "system": system, **result})
        save()
        verdict = "ERROR" if result["error"] else "hit " if result["top1"] else "top3" if result["top3"] else "MISS"
        print(f"  {system:8} {verdict} {result['time_s']:6.1f}s {result['tokens']:7} tok  {result['ranked'] or result['error'][:140]}", flush=True)

    blank = {**{k: 0 for k in FIELDS}, "model": "", "ranked": "", "top1": False, "top3": False}
    print(f"{len(scenarios)} scenarios x {args.runs} runs on {args.target}, model {model}\nResults: {out}", flush=True)
    try:
        for run in range(1, args.runs + 1):
            for s in scenarios:
                systems = [x for x in ("exhibit", "baseline") if (s["id"], run, x) not in done and not (x == "baseline" and args.skip_baseline)]
                if not systems:
                    continue
                print(f"[run {run}] {s['id']} {s['name']}", flush=True)
                try:
                    alert = target.start(s)
                    if "exhibit" in systems:
                        record(s, run, "exhibit", run_exhibit(cases, orchestrator, alert, s["ground_truth"], out / "runs" / f"{s['id']}-{run}-exhibit.json"))
                    if "baseline" in systems:
                        incident = cases.receive_alertmanager([AlertmanagerAlert(**{**alert, "fingerprint": f"b-{s['id']}-{run}-{time.time()}"})])[0]
                        record(s, run, "baseline", run_baseline_system(incident, s["ground_truth"], out / "runs" / f"{s['id']}-{run}-baseline.json"))
                except QuotaStop:
                    raise
                except Exception as exc:  # e.g. the fault could not be injected: record it, do not hide it
                    for x in systems:
                        if (s["id"], run, x) not in {(r["scenario"], r["run"], r["system"]) for r in rows}:
                            record(s, run, x, {**{k: blank[k] for k in FIELDS[3:]}, "error": f"{type(exc).__name__}: {exc}"[:300]})
                finally:
                    target.stop(s)
                time.sleep(args.pause)
    except KeyboardInterrupt:
        print(f"\nStopped. Continue with --resume {out}")
    except QuotaStop as exc:
        print(f"\nStopped early: {exc}.\nContinue with --resume {out} --runs {args.runs} --model {model}")
    finally:
        target.close()

    if not rows:
        return 1
    total = summarise(rows, scenarios, out.name, target.data_source, model)["summary"]
    print(f"\n{'':10}{'top-1':>8}{'top-3':>8}{'median':>9}{'tokens':>9}{'cost':>10}{'failed':>8}")
    for name in ("baseline", "exhibit"):
        t = total[name]
        if t["runs"]:
            print(f"{name:10}{t['top1_accuracy']:>8.0%}{t['top3_accuracy']:>8.0%}{t['median_time_s']:>8}s{t['tokens_per_incident']:>9}{'$' + format(t['cost_per_incident_usd'], '.4f'):>10}{t['failed_runs']:>8}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
