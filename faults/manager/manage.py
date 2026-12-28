"""Operator terminal only. No API, agent integration or unattended approval flag."""
import argparse
from contextlib import redirect_stdout
from datetime import datetime, timezone
from io import StringIO
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time
from uuid import UUID

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "faults/guard"))
import operator_cli as guard

ISOLATED = {
    "F01": "Stop payment for Charge",
    "F02": "Stop shipping for GetQuote (before payment)",
    "F03": "Stop currency for Convert",
    "F04": "Delay Charge by 2.5 seconds",
    "F05": "Delay ShipOrder by 2.5 seconds",
    "F06": "Point the payment client at a closed local port",
    "F07": "Point the shipping client at a closed local port",
    "F11": "Delay Charge by four seconds during a recommendation rollout",
    "F12": "Send a false latency alert with a healthy checkout",
}
GUARDED = {"healthy": "Normal synthetic payment and shipment",
           "F08": "Reject ShipOrder after payment, before dispatch"}
SCENARIOS = {**GUARDED, **ISOLATED}


def preview(case):
    print(case, "-", SCENARIOS[case])
    if case in ISOLATED:
        print("Disposable Compose network only. One test plus baseline and postcheck purchases.")
        print("The harness checks restored listeners and removes its own project on normal exit.")
        print("After a crash check for leftover resources in faults/rehearsal/README.md.")
    else:
        print("kind-exibit-lab / boutique. One synthetic USD purchase. No retries or recovery.")
        if case == "F08":
            print("Requires a healthy control on the same revisions within 30 minutes.")
            print("60-second expiry. Only this order is targeted. A paid order may remain open.")
            print("The backend may use one Gemini request for the refusal.")


def consent(phrase):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise SystemExit("An interactive human operator is required.")
    start = time.monotonic()
    answer = input("Type " + phrase + " to continue, or press Enter to cancel: ")
    if answer != phrase or time.monotonic() - start >= 180:
        raise SystemExit("Cancelled or expired. No execution requested.")


def inspect(key):
    row = guard.journal("inspect", str(key))
    print(row["scenario"], row["phase"], "active:", row["active"], "expired:", row["expired"])
    if row.get("expires"):
        print("Window ends", datetime.fromtimestamp(row["expires"], timezone.utc).isoformat())
    print("Events:", " -> ".join(event["event_type"] for event in row["events"]) or "none")


def run(case):
    preview(case)
    if case in ISOLATED:
        consent(f"RUN ISOLATED {case} {secrets.token_hex(3)}")
        subprocess.run([sys.executable, "-B", "faults/rehearsal/run.py", "--approve-isolated",
                        "--cases", case, "--output", str(ROOT.parent / ".work/rehearsals")],
                       cwd=ROOT, check=True)
        return
    seconds = 60 if case == "F08" else 0
    revision = guard.preflight()
    consent(f"RESERVE {case}")
    plan = guard.journal("plan", revision, str(seconds))
    key = str(UUID(plan["id"]))
    if (plan["scenario"], plan["duration"], plan["revision"], plan["phase"]) != (
            case, seconds, revision, "pending"):
        raise SystemExit("Plan mismatch. No checkout.")
    print("One-use reservation", key, "valid until", plan["preview_expires"])
    consent(f"APPROVE {case} {key}")
    # The existing guard rechecks revisions, pending state and duration.
    # The journal atomically verifies age, control and overlapping windows.
    try:
        with redirect_stdout(StringIO()):
            guard.execute(key, seconds)
    except (SystemExit, Exception, KeyboardInterrupt):
        raise SystemExit(f"Unconfirmed outcome. Do not repeat. Inspect {key} before proceeding.") from None
    inspect(key)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="cmd", required=True)
    commands.add_parser("list")
    commands.add_parser("check")
    commands.add_parser("inspect").add_argument("id", type=UUID)
    for name in ("preview", "run"):
        commands.add_parser(name).add_argument("case", choices=SCENARIOS)
    args = parser.parse_args()
    if args.cmd == "list":
        for case, text in SCENARIOS.items():
            print(f"{case:8} {'kind' if case in GUARDED else 'isolated':10} {text}")
    elif args.cmd == "preview":
        preview(args.case)
    elif sys.platform != "linux":
        parser.error("Use the Ubuntu operator terminal.")
    elif args.cmd == "check":
        guard.preflight()
        print("Guarded deployments and telemetry endpoints reachable.")
    elif args.cmd == "inspect":
        inspect(args.id)
    else:
        os.umask(0o077)
        run(args.case)


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt, subprocess.SubprocessError, OSError, ValueError, KeyError):
        sys.exit("Operation incomplete. Check the journal or isolated project before doing anything else.")
