"""Read the live alert pipeline. --probe creates and removes a unique zero-replica deployment."""
import argparse
import json
from pathlib import Path
import secrets
import shutil
import subprocess
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

PROM = "http://127.0.0.1:9090/api/v1"
AM = "http://127.0.0.1:9093/api/v2"
LAB = "http://127.0.0.1:18000"
EXPECTED = {"BoutiqueServiceUnavailable", "BoutiquePodRestarts", "CheckoutHighLatency",
            "BoutiqueHighErrorRate", "CheckoutShippingFailure", "LabScrapeFailed"}


def get(url):
    with urlopen(url, timeout=8) as response:
        return json.load(response)


def require(ok, message):
    if not ok:
        raise SystemExit("FAIL " + message)
    print("PASS " + message, flush=True)


def check():
    rules = [r for group in get(PROM + "/rules")["data"]["groups"]
             if group["name"] == "exhibit-lab" for r in group["rules"]]
    require({r["name"] for r in rules} == EXPECTED and all(r["health"] == "ok" for r in rules),
            "six lab alert rules evaluated successfully")
    targets = get(PROM + "/alertmanagers")["data"]["activeAlertmanagers"]
    require(any("alertmanager:9093/" in t["url"] for t in targets), "Prometheus found Alertmanager")
    require(get(AM + "/status")["versionInfo"]["version"], "Alertmanager API")
    require(isinstance(get(LAB + "/deliveries"), list), "lab delivery history")


def wait_for(find, description):
    deadline = time.monotonic() + 110
    while time.monotonic() < deadline:
        result = find()
        if result:
            return result
        time.sleep(3)
    raise SystemExit("Timed out waiting for " + description)


def probe():
    kubectl = shutil.which("kubectl") or str(Path.home() / ".local/bin/kubectl")
    command = [kubectl, "--context", "kind-exibit-lab", "-n", "boutique"]
    name = "exibit-alert-probe-" + secrets.token_hex(5)
    labels = {"app": name}
    obj = {"apiVersion": "apps/v1", "kind": "Deployment", "metadata": {"name": name},
           "spec": {"replicas": 0, "selector": {"matchLabels": labels},
                    "template": {"metadata": {"labels": labels}, "spec": {"containers": [
                        {"name": "probe", "image": "registry.k8s.io/pause:3.10"}]}}}}

    def matches(alert):
        return (alert["labels"].get("service") == name
                and alert["labels"].get("alertname") == "BoutiqueServiceUnavailable")

    def receipt(status):
        return next((r for r in get(LAB + "/deliveries") if matches(r) and r["status"] == status), None)

    subprocess.run(command + ["create", "-f", "-"], input=json.dumps(obj), text=True, check=True)
    try:
        firing = wait_for(lambda: receipt("firing"), "authenticated firing webhook")
        active = next((a for a in get(AM + "/alerts") if matches(a)), None)
        require(active and active["fingerprint"] == firing["fingerprint"]
                and firing["environment"] == "exibit-lab", "active fingerprint and firing receipt match")
        # Reuse the real alert, without a token. A rejected request must not create an incident.
        request = Request(LAB + "/api/v1/alerts/webhook", json.dumps({"alerts": [dict(
            active, status="firing")]}).encode(), {"Content-Type": "application/json"})
        try:
            urlopen(request, timeout=8).close()
        except HTTPError as exc:
            require(exc.code == 401, "unauthenticated delivery rejected")
        else:
            raise SystemExit("Unexpectedly accepted an unauthenticated webhook")
    finally:
        # Only remove the uniquely named deployment created by this run.
        subprocess.run(command + ["delete", "deployment", name, "--timeout=30s"], check=True)
    resolved = wait_for(lambda: receipt("resolved"), "resolved webhook")
    require((resolved["fingerprint"], resolved["started"]) == (firing["fingerprint"], firing["started"])
            and resolved["ended"] >= resolved["started"], "matching resolved receipt")
    require(not any(matches(a) for a in get(AM + "/alerts")), "probe cleared from Alertmanager")
    cases = [inc for inc in get(LAB + "/api/incidents") if inc["service"] == name]
    require(len(cases) == 1 and cases[0]["status"] == "new"
            and cases[0]["alert_fingerprint"].startswith(firing["fingerprint"] + "@"),
            "one incident retained for human review")
    print(cases[0]["id"], name, firing["fingerprint"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", action="store_true", help="Create a test deployment and lab incident")
    args = parser.parse_args()
    check()
    if args.probe:
        probe()
