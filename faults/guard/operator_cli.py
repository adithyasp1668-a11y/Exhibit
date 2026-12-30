"""Private lab operator CLI. Never expose this command to an agent or web route."""
import argparse
import getpass
import json
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.error import HTTPError
from urllib.request import urlopen
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "infra/monitoring/lab"))
from verify_traces import checkout

KUBE = [shutil.which("kubectl") or str(Path.home() / ".local/bin/kubectl"),
        "--context", "kind-exibit-lab", "-n", "boutique", "--request-timeout=10s"]


def kubectl(*args):
    return subprocess.check_output(KUBE + list(args), text=True).strip()


def journal(*args):
    return json.loads(kubectl("exec", "deployment/exibit-journal", "--",
                              "python", "-B", "/app/journal.py", *args))


def preflight():
    if kubectl("get", "node", "exibit-lab-control-plane", "-o", "name") != "node/exibit-lab-control-plane":
        raise SystemExit("Unexpected Kubernetes node")
    names = ["frontend", "checkoutservice", "shippingservice", "paymentservice", "exibit-journal"]
    resources = json.loads(kubectl("get", "deploy", *names, "-o", "json"))["items"]
    revisions = {}
    for r in resources:
        meta, status = r["metadata"], r["status"]
        name = meta["name"]
        if (meta["namespace"] != "boutique" or status.get("observedGeneration") != meta["generation"]
                or any(status.get(f) != 1 for f in ("replicas", "readyReplicas", "updatedReplicas", "availableReplicas"))):
            raise SystemExit(f"Not ready: {name}")
        container = r["spec"]["template"]["spec"]["containers"][0]
        if name in ("shippingservice", "checkoutservice"):
            if (not container["image"].startswith("exibit-" + name.removesuffix("service") + ":")
                    or not any(v["mountPath"] == "/run/exibit" and v.get("readOnly")
                               for v in container.get("volumeMounts", []))):
                raise SystemExit("Unrecognized instrumentation")
        revisions[name] = f'{meta["uid"]}:{meta["generation"]}'
    if set(revisions) != set(names):
        raise SystemExit("Incomplete deployment inventory")
    for url in ("9090/-/ready", "9093/-/ready", "16686/api/services", "3100/ready", "8080/"):
        with urlopen("http://127.0.0.1:" + url, timeout=10) as response:
            response.read()
    return ",".join(revisions[k] for k in sorted(names))


def execute(key, duration):
    r = journal("inspect", key)
    if r["phase"] != "pending" or r["duration"] != duration or r["revision"] != preflight():
        raise SystemExit("Refused stale, changed or already claimed plan")
    r = journal("approve", key, r["revision"], getpass.getuser())
    print("Approved one purchase", key, "trace", r["trace"], flush=True)
    try:
        checkout(lab_id=key, trace_id=r["trace"])
    except HTTPError as error:
        if not duration or error.code != 500:
            raise
        print("Storefront returned HTTP 500. Checking journal before attributing cause.")
    finally:
        result = journal("inspect", key)
        print(json.dumps(result, indent=2))
    expected = "rejected" if duration else "confirmed"
    if result["phase"] != expected or not result["receipt"] or bool(result["tracking"]) == bool(duration):
        raise SystemExit("Unexpected outcome. Stop and reconcile. Do not repeat checkout.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="cmd", required=True)
    commands.add_parser("preflight")
    preview = commands.add_parser("preview")
    preview.add_argument("mode", choices=["healthy", "F08"])
    preview.add_argument("--seconds", type=int, default=60)
    commands.add_parser("inspect").add_argument("id", type=UUID)
    run = commands.add_parser("execute")
    run.add_argument("id", type=UUID)
    consent = run.add_mutually_exclusive_group(required=True)
    consent.add_argument("--approve-healthy", action="store_true")
    consent.add_argument("--approve-f08-with-expiry", type=int, metavar="SECONDS")
    args = parser.parse_args()
    if args.cmd == "execute":
        if not args.approve_healthy and not 30 <= args.approve_f08_with_expiry <= 300:
            parser.error("Approval must specify a window of 30 to 300 seconds")
        execute(str(args.id), 0 if args.approve_healthy else args.approve_f08_with_expiry)
    elif args.cmd == "preview":
        if args.mode == "F08" and not 30 <= args.seconds <= 300:
            parser.error("F08 must specify 30 to 300 seconds")
        plan = journal("plan", preflight(), str(0 if args.mode == "healthy" else args.seconds))
        print("One synthetic USD purchase in kind-exibit-lab/boutique.")
        if args.mode == "F08":
            print("Reject only this transaction's ShipOrder before dispatch. Auto-expiry. No retry.")
        print(json.dumps(plan, indent=2))
    elif args.cmd == "inspect":
        print(json.dumps(journal("inspect", str(args.id)), indent=2))
    else:
        print("PASS lab deployments and monitoring endpoints", preflight())
