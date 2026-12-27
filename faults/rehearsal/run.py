"""Operator-only disposable rehearsal. Requires Linux, local Docker and explicit approval."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import signal
import subprocess
import time
from uuid import uuid4

HERE = Path(__file__).resolve().parent
OUTAGE = {"F01": "paymentservice", "F02": "shippingservice", "F03": "currencyservice"}
FAIL = {"F01": "Charge", "F02": "GetQuote", "F03": "Convert", "F06": "Charge", "F07": "GetQuote"}
DELAY = {"F04": "Charge", "F05": "ShipOrder", "F11": "Charge"}
CASES = ["F12", "F01", "F02", "F03", "F04", "F05", "F06", "F07", "F11"]


def stamp():
    return datetime.now(timezone.utc).isoformat()


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def validate(case, data):
    calls = data["spans"]
    check([s["operation"] for s in calls].count("PlaceOrder") == 1, "expected one checkout")
    check("PlaceOrder" in data["logs"], "checkout log missing")
    charge = [s for s in calls if s["operation"] == "Charge"]
    shipment = [s for s in calls if s["operation"] == "ShipOrder"]
    check(len(charge) <= 1 and len(shipment) <= 1, "duplicate payment or shipment attempt")
    if case in FAIL:
        check(data["grpc_status"] != "OK" and not shipment and "PaymentReceipt" not in data["logs"],
              "unexpected success, receipt or shipment")
        check(any(s["operation"] == FAIL[case] and s["error"] for s in calls), "wrong failing RPC")
        if FAIL[case] != "Charge":
            check(not charge, "payment reached unexpectedly")
    else:
        check(data["grpc_status"] == "OK" and len(charge) == len(shipment) == 1
              and "PaymentReceipt" in data["logs"] and not any(s["error"] for s in calls),
              "expected successful checkout and receipt")
    if case in DELAY:
        slow = next(s for s in calls if s["operation"] == DELAY[case])
        check(slow["duration_us"] >= 2_400_000, "latency not observed")
    if case == "F12":
        check(data["alert"] and max(s["duration_us"] for s in calls) < 2_000_000, "control was not healthy")


def save(path, data):
    with path.open("x", encoding="utf8") as f:
        json.dump(data, f, indent=2)


def ablate(source, removed):
    # Do not copy case IDs, truth, operator fields, payment data or original trace links.
    allowed = {"logs", "spans", "readiness", "endpoint_checks", "grpc_status", "alert"}
    return {k:v for k,v in source.items() if k in allowed and k != removed}


def freeze_f09(path):
    original = json.loads(path.read_text(encoding="utf-8-sig"))
    check(original["events"][-1]["event_type"] == "SHIPPING_REJECTED"
          and original["calls"]["ShipOrder"]["client_error"], "expected verified F08 snapshot")
    labels = {"PaymentReceipt", "PlaceOrder", "ShipOrder", "GetQuote"}
    logs = [item for item in original["logs"] if item[0] in labels and item[1] in
            ("received", "acknowledged", "observed", "started", "completed") and item[2] in ("error","info")]
    check(logs and original["alert_window"], "missing non-trace evidence")
    return ablate({"logs": logs, "alert": [{"status": r["status"], "received": r["received"]}
                                            for r in original["alert_window"]]}, "spans")


class Sandbox:
    def __init__(self, output):
        self.name = "exibit-rehearsal-" + uuid4().hex[:12]
        self.output = output / self.name
        self.output.mkdir(parents=True)
        (self.output / "blind").mkdir()
        self.operator = self.output / "private"
        self.operator.mkdir(mode=0o700)
        self.env = {**os.environ, "PROBE_IMAGE": "exibit-rehearsal:probe",
                    "SHIP_IMAGE": self.image("shipping"), "COMPOSE_PROFILES": ""}
        self.command = ["docker", "compose", "--progress", "quiet", "--project-name", self.name, "-f", str(HERE / "compose.yaml")]
        self.index = {}

    def image(self, service):
        return subprocess.check_output(["bash","image.sh",service], cwd=HERE, text=True).strip()

    def compose(self, *args, timeout=45):
        return subprocess.check_output(self.command + list(args), cwd=HERE, env=self.env,
                                       text=True, timeout=timeout).strip()

    def ready(self):
        states = json.loads(self.compose("run","--rm","-T","--no-deps","runner","python","probe.py","ready"))
        check(states and all(states.values()), "dependency unavailable: " + str(states))
        return states

    def capture(self, case, data, **private):
        opaque = uuid4().hex
        save(self.output / "blind" / (opaque + ".json"), data)
        self.index[case] = opaque
        save(self.operator / (opaque + ".json"), {"case": case, "recorded_at": stamp(), **private})
        print("PASS", case, opaque, flush=True)

    def run_case(self, case):
        start = stamp()
        rollout = {}
        down = OUTAGE.get(case)
        try:
            if down:
                self.compose("stop", "-t", "1", down)
            cmd = self.command + ["run","--rm","-T","--no-deps","runner","python","probe.py",case]
            if case == "F11":
                old = self.compose("ps","-q","recommendationservice")
                with subprocess.Popen(cmd, cwd=HERE, env=self.env, text=True, stdout=subprocess.PIPE) as child:
                    import select
                    if not select.select([child.stdout], [], [], 20)[0]:
                        child.kill()
                        raise RuntimeError("no rollout signal")
                    check(child.stdout.readline().strip() == "READY_FOR_ROLLOUT", "missing rollout signal")
                    time.sleep(.4)
                    rollout["started_us"] = time.time_ns()//1000
                    self.compose("up","-d","--no-deps","--force-recreate","recommendationservice")
                    new = self.compose("ps","-q","recommendationservice")
                    check(old and new and old != new, "unrelated rollout did not occur")
                    rollout["changed"] = True
                    stdout, _ = child.communicate(timeout=32)
                    check(child.returncode == 0, "rollout checkout failed")
            else:
                stdout = subprocess.check_output(cmd, cwd=HERE, env=self.env, text=True, timeout=45)
            data = json.loads(stdout.strip().splitlines()[-1])
            validate(case, data)
            if rollout:
                slow = next(s for s in data["spans"] if s["operation"] == "Charge")
                check(slow["start_us"] <= rollout["started_us"] < slow["start_us"] + slow["duration_us"],
                      "rollout did not overlap Charge")
                data["events"] = [{"service":"recommendationservice", "type":"rollout",
                                   "observed_us":rollout["started_us"]}]
        finally:
            if down:
                self.compose("start", down)
        healthy = self.ready()
        self.capture(case, data, start=start, rollout=rollout, restored=healthy, release="v0.10.8")
        if case == "F06":
            self.capture("F10", ablate(data, "logs"), original=self.index[case], withheld="logs")

    def run(self, cases, prior):
        check(not os.getenv("DOCKER_HOST") and subprocess.check_output(
            ["docker","context","show"], text=True).strip() in ("default","desktop-linux"), "local Docker required")
        print("Operator output", self.output, flush=True)
        subprocess.run(["docker","build","-q","--build-arg","CHECKOUT_IMAGE="+self.image("checkout"),
                        "-t",self.env["PROBE_IMAGE"],"."], cwd=HERE, check=True, timeout=120)
        if prior:
            self.capture("F09", freeze_f09(prior), original="F08", withheld="traces")
        try:
            self.compose("up","-d",timeout=90)
            self.ready()
            self.run_case("baseline")
            for case in cases:
                self.run_case(case)
            self.run_case("postcheck")
        finally:
            self.compose("down","--volumes","--remove-orphans",timeout=60)
            check(not self.compose("ps","-a","-q"), "cleanup incomplete")
            save(self.operator / "index.json", self.index)
            print("CLEANUP verified", self.name, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--approve-isolated", action="store_true", required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--f08-evidence", type=Path)
    p.add_argument("--cases", choices=CASES, nargs="+", default=CASES)
    args = p.parse_args()
    if len(args.cases) != len(set(args.cases)):
        p.error("Each scenario can run only once")
    if args.output.resolve().is_relative_to(HERE.parents[1]):
        p.error("Use a private output directory outside the team repository")
    def stop(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop)
    Sandbox(args.output.resolve()).run(args.cases, args.f08_evidence)
