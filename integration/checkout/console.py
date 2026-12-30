"""Manage an already provisioned, private Windows/WSL demo from the repo root."""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess as sp
import sys
import time
import uuid

import httpx

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT.parent / ".work/local-integration"
WSL = ["wsl.exe", "-d", "Ubuntu-24.04", "--exec"]
LOCAL = [sys.executable, "-B", "integration/checkout/local.py"]
FORWARDS = [8080, 9090, 9093, 18000, 3100, 16686, 8765, 8766]
MARK = STATE / "managed"
STOP = STATE / "stop.request"
BEAT = STATE / "sync.ok"
LOCK = STATE / "console.lock"


def listening(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=.25):
            return True
    except OSError:
        return False


def acquire():
    import msvcrt
    handle = LOCK.open("a+b")
    handle.seek(0)
    try:
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        return handle
    except OSError:
        handle.close()
        return None


def running():
    if not LOCK.exists():
        return False
    lock = acquire()
    if lock is None:
        return True
    lock.close()
    return False


def ready_api():
    try:
        return httpx.get("http://127.0.0.1:8000/openapi.json", timeout=2,
                         trust_env=False).status_code == 200
    except httpx.HTTPError:
        return False


def supervise(tag):
    lock = acquire()
    if lock is None:
        return 1
    children = {}
    try:
        MARK.write_text(tag)
        BEAT.unlink(missing_ok=True)
        occupied = [p for p in FORWARDS + [3000, 8000] if listening(p)]
        if occupied:
            raise RuntimeError(f"Ports in use {occupied}. Stop existing manual sessions first.")
        node = sp.check_output(["docker", "inspect", "-f", "{{.State.Running}}",
                                "exibit-lab-control-plane"], timeout=10, text=True).strip()
        if node == "false":
            sp.run(WSL + ["bash", "infra/monitoring/lab/lab.sh", "start"], check=True, timeout=620)
        elif node != "true":
            raise RuntimeError("Cannot confirm node state")

        def launch(name, command, cwd=ROOT):
            with (STATE / (name + ".log")).open("wb") as log:
                children[name] = sp.Popen(command, cwd=cwd, stdout=log, stderr=sp.STDOUT,
                    stdin=sp.PIPE if name in {"ports", "api"} else sp.DEVNULL,
                    env={**os.environ, "EXIBIT_MANAGED_SYNC": "1"})
        def wait_for(test, label, seconds):
            deadline = time.monotonic() + seconds
            while True:
                if STOP.exists() and STOP.read_text() == tag:
                    raise InterruptedError()
                for name, child in children.items():
                    if child.poll() is not None:
                        raise RuntimeError(f"{name} exited. Inspect {name}.log privately.")
                if test():
                    return
                if time.monotonic() > deadline:
                    raise RuntimeError("Timed out waiting for " + label)
                time.sleep(.5)

        launch("ports", WSL + ["bash", "integration/checkout/ports.sh"])
        wait_for(lambda: all(map(listening, FORWARDS)), "loopback forwards", 55)
        launch("api", LOCAL + ["api"])
        wait_for(ready_api, "backend", 60)
        launch("site", ["node", "node_modules/next/dist/bin/next", "start",
                        "--hostname", "127.0.0.1", "--port", "3000"], ROOT / "frontend")
        wait_for(lambda: listening(3000), "website", 30)
        launch("watch", LOCAL + ["watch"])
        wait_for(BEAT.exists, "first journal and alert sync", 60)
        MARK.write_text(tag + ".ready")
        wait_for(lambda: False, "operator stop", float("inf"))
    except InterruptedError:
        return 0
    except Exception as exc:
        print(str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__, flush=True)
        return 1
    finally:
        for name, child in reversed(children.items()):
            if child.poll() is None:
                if child.stdin is not None:
                    child.stdin.close()
                else:
                    child.terminate()
                if name == "api":
                    child.wait()
                    continue
                try:
                    child.wait(timeout=8)
                except sp.TimeoutExpired:
                    child.kill()
                    child.wait()
        BEAT.unlink(missing_ok=True)
        MARK.unlink(missing_ok=True)
        lock.close()


def start():
    if running():
        print("Already managed. Use status or doctor.")
        return 0
    for path in [ROOT / "frontend/.next/BUILD_ID", ROOT / "frontend/node_modules/next/dist/bin/next",
                 *(STATE / f for f in (".env", "access.json", "adapter.json", "approve.pem", "alertmanager.token"))]:
        if not path.is_file():
            print("Missing", path.name, "See integration/checkout/README.md")
            return 1
    tag = uuid.uuid4().hex
    with (STATE / "console.log").open("wb") as log:
        child = sp.Popen([sys.executable, "-B", __file__, "_serve", tag],
                         creationflags=sp.CREATE_NO_WINDOW, stdout=log, stderr=sp.STDOUT,
                         stdin=sp.DEVNULL)
    for _ in range(1740):
        if child.poll() is not None:
            print("Startup failed. Check ../.work/local-integration/console.log")
            return 1
        if MARK.exists() and MARK.read_text() == tag + ".ready":
            print("Started http://127.0.0.1:3000/transactions and completed first sync. Run doctor.")
            return 0
        time.sleep(.5)
    print("Startup still pending. Check status.")
    return 1


def stop():
    if not running():
        print("No managed session.")
        return 0
    if not MARK.is_file():
        return 1
    STOP.write_text(MARK.read_text().split(".")[0])
    for _ in range(80):
        if not running():
            print("Stopped managed processes. Kubernetes and persistent data retained.")
            return 0
        time.sleep(.5)
    print("Shutdown pending. No unrelated processes were stopped.")
    return 1


if __name__ == "__main__":
    os.chdir(ROOT)
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["start", "stop", "status", "doctor", "_serve"])
    parser.add_argument("tag", nargs="?")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if args.action == "_serve":
        sys.exit(supervise(args.tag))
    if args.action in ("start", "stop"):
        sys.exit(start() if args.action == "start" else stop())
    from diagnostics import report
    sys.exit(report(args.action, args.json, STATE, WSL, running()))
