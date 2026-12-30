"""Human-operated, disposable frontend proof. Run inside WSL. Never patches Boutique."""
from datetime import datetime, timezone
import hashlib
import json
import re
import selectors
import subprocess
import sys
import time
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler
from uuid import uuid4

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

K = ["kubectl", "--context", "kind-exibit-lab", "--request-timeout=12s"]
KEY = "PRODUCT_CATALOG_SERVICE_ADDR"
CAT = "productcatalogservice"
HOST = CAT + ".boutique.svc.cluster.local"
TARGET = "frontend-proof"
LABEL = "exhibit-run"
POLICY = "boutique-catalog-port-v1"


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def emit(stage, **facts):
    print(json.dumps(dict(stage=stage, observed_at=datetime.now(timezone.utc).isoformat(), **facts)), flush=True)


def api(ns, *args, value=None):
    command = K + ["-n", ns, *args, "-o", "json"]
    if value is not None:
        command += ["-f", "-"]
    result = subprocess.run(command, input=canonical(value) if value else None,
                            capture_output=True, timeout=20)
    if result.returncode:
        raise RuntimeError("Kubernetes failed during " + args[0] + " in " + ns)
    return json.loads(result.stdout)


def endpoint():
    service = api("boutique", "get", "service", CAT)
    ports = service["spec"]["ports"]
    require(len(ports) == 1 and ports[0]["protocol"] == "TCP", "Ambiguous service port")
    port = ports[0]["port"]
    slices = api("boutique", "get", "endpointslices", "-l", "kubernetes.io/service-name=" + CAT)
    require(any(e["conditions"].get("ready") is True for s in slices["items"]
                for e in s["endpoints"]), "No ready catalogue endpoint")
    require(1 <= port < 65535, "No safe port pair")
    return f"{HOST}:{port}", f"{HOST}:{port + 1}"


def manifest(ns, address):
    original = api("boutique", "get", "deployment", "frontend")
    src = original["spec"]["template"]["spec"]["containers"][0]
    values = {e["name"]: e.get("value") for e in src["env"]}
    require(values[KEY] == address.replace(HOST, CAT), "Original configuration differs")
    pods = api("boutique", "get", "pods", "-l", "app=frontend")["items"]
    require(len(pods) == 1 and pods[0]["status"]["containerStatuses"][0]["ready"], "Unstable baseline")
    digest = pods[0]["status"]["containerStatuses"][0]["imageID"]
    require(re.fullmatch(r"us-central1-docker.pkg.dev/online-boutique-ci/microservices-demo/frontend@sha256:[0-9a-f]{64}",
                         digest), "Unexpected frontend image")
    env = {KEY: address, "PORT": "8080", "ENABLE_PROFILER": "0", "ENABLE_TRACING": "0",
           "CHECKOUT_SERVICE_ADDR": "127.0.0.1:1", "SHOPPING_ASSISTANT_SERVICE_ADDR": "127.0.0.1:1"}
    for name in ("CURRENCY", "CART", "RECOMMENDATION", "SHIPPING", "AD"):
        key = name + "_SERVICE_ADDR"
        host, port = values[key].split(":")
        require(host == name.lower() + "service" and port.isdigit(), "Unknown dependency")
        env[key] = f"{host}.boutique.svc.cluster.local:{port}"
    labels = {LABEL: ns}
    container = dict(name=TARGET, image=digest, imagePullPolicy="Never",
                     env=[dict(name=k, value=v) for k, v in env.items()],
                     securityContext={"readOnlyRootFilesystem": True, "allowPrivilegeEscalation": False,
                                      "capabilities": {"drop": ["ALL"]}},
                     resources={"limits": {"memory": "128Mi", "cpu": "250m"}},
                     readinessProbe={"tcpSocket": {"port": 8080}, "periodSeconds": 2})
    return dict(apiVersion="apps/v1", kind="Deployment", metadata=dict(name=TARGET, namespace=ns, labels=labels),
                spec=dict(replicas=1, strategy={"type": "Recreate"}, selector={"matchLabels": labels},
                          template=dict(metadata=dict(labels=labels),
                                        spec=dict(automountServiceAccountToken=False, containers=[container]))))


def state(ns, deploy):
    meta = deploy["metadata"]
    require(re.fullmatch("exhibit-proof-[a-f0-9]{12}", ns) and meta["namespace"] == ns
            and meta["name"] == TARGET and meta["labels"][LABEL] == ns, "Wrong deployment")
    c = deploy["spec"]["template"]["spec"]["containers"][0]
    require(c["name"] == TARGET and c["env"][0]["name"] == KEY, "Unexpected template")
    return dict(namespace=ns, uid=meta["uid"], generation=meta["generation"],
                template_digest=hashlib.sha256(canonical(deploy["spec"]["template"])).hexdigest(),
                current=c["env"][0]["value"], artifact=c["image"].split("@")[-1])


def plan_for(base, corrected, now):
    return dict(action="restore_catalogue_port", policy=POLICY, base=base, desired=corrected,
                id=uuid4().hex, expires=now + 120)


def validate(plan, signature, public, actual, endpoints, used, now):
    public.verify(signature, canonical(plan))
    correct, wrong = endpoints
    require(plan["policy"] == POLICY and plan["action"] == "restore_catalogue_port", "Unknown policy")
    require(plan["id"] not in used and now < plan["expires"] <= now + 120, "Expired or used plan")
    require(plan["base"] == actual and actual["current"] == wrong and plan["desired"] == correct,
            "Drift or unapproved target")
    used.add(plan["id"])


def change(ns, base, desired, dry=False):
    # Atomic compare and swap. Only this disposable deployment's first environment value can change.
    current = api(ns, "get", "deployment", TARGET)
    require(state(ns, current) == base, "Deployment changed")
    path = "/spec/template/spec/containers/0/env/0/value"
    patch = [{"op": "test", "path": "/metadata/resourceVersion", "value": current["metadata"]["resourceVersion"]},
             {"op": "test", "path": path, "value": base["current"]},
             {"op": "replace", "path": path, "value": desired}]
    args = ["patch", "deployment", TARGET, "--type=json", "-p", canonical(patch).decode()]
    if dry:
        args.append("--dry-run=server")
    result = state(ns, api(ns, *args))
    require(result["current"] == desired, "Patch mismatch")
    return result


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def probe(ns, pod):
    with subprocess.Popen(K + ["-n", ns, "port-forward", "pod/" + pod, ":8080", "--address=127.0.0.1"],
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout, selectors.EVENT_READ)
                require(selector.select(12), "Port forward timeout")
                port = re.search(rb"127.0.0.1:(\d+)", proc.stdout.readline())
                require(port, "No private port")
            client = build_opener(ProxyHandler({}), NoRedirect())
            try:
                with client.open("http://127.0.0.1:" + port[1].decode() + "/", timeout=8) as response:
                    html = response.read(1_000_000)
                    return response.status, len(set(re.findall(rb"/product/[A-Z0-9]+", html)))
            except HTTPError as error:
                return error.code, 0
            except TimeoutError:
                return None, 0
        finally:
            proc.terminate()


def verify(ns, expected, phase):
    deadline = time.monotonic() + 65
    while time.monotonic() < deadline:
        deploy = api(ns, "get", "deployment", TARGET)
        require(state(ns, deploy) == expected, "Unexpected rollout")
        status = deploy.get("status", {})
        if (status.get("observedGeneration") == expected["generation"]
                and all(status.get(k) == 1 for k in ("readyReplicas", "updatedReplicas", "replicas"))):
            pods = api(ns, "get", "pods", "-l", LABEL + "=" + ns)["items"]
            if len(pods) == 1:
                pod = pods[0]
                c = pod["status"]["containerStatuses"][0]
                require(c["ready"] and c["imageID"].split("@")[-1] == expected["artifact"]
                        and pod["spec"]["containers"][0]["env"][0]["value"] == expected["current"],
                        "Running pod differs")
                code, products = probe(ns, pod["metadata"]["name"])
                emit(phase, http_status=code, read_timeout=code is None, distinct_products=products, **expected)
                return code, products
        time.sleep(2)
    raise RuntimeError("Rollout timeout")


def run():
    ns = "exhibit-proof-" + uuid4().hex[:12]
    correct, wrong = endpoint()
    spec = manifest(ns, correct)
    emit("preview", namespace=ns, service=CAT, original=correct, fault=wrong, correction=correct)
    print("Type APPROVE ISOLATED PORT TEST to run this one test and cleanup:", file=sys.stderr)
    require(input().strip()
            == "APPROVE ISOLATED PORT TEST", "Cancelled")
    namespace = dict(apiVersion="v1", kind="Namespace", metadata=dict(name=ns, labels={LABEL: ns}))
    created = api(ns, "create", value=namespace)
    try:
        initial = state(ns, api(ns, "create", value=spec))
        healthy = verify(ns, initial, "baseline")
        require(healthy[0] == 200 and healthy[1] > 0, "Baseline failed")
        broken = change(ns, initial, wrong)
        require(verify(ns, broken, "fault")[0] in (None, 500), "Expected a failed storefront read")
        original = api("boutique", "get", "pods", "-l", "app=frontend")["items"]
        require(len(original) == 1, "Ambiguous control")
        control = probe("boutique", original[0]["metadata"]["name"])
        emit("control", http_status=control[0], distinct_products=control[1])
        require(control == healthy, "Original storefront also affected")
        require(endpoint() == (correct, wrong), "Service drift")
        preview = change(ns, broken, correct, dry=True)
        plan = plan_for(broken, correct, time.time())
        emit("dry_run", plan=plan, expected_template=preview["template_digest"])
        # Session signature seals the exact pre-authorized correction. No remote approval identity implied.
        key = Ed25519PrivateKey.generate()
        signature = key.sign(canonical(plan))
        used = set()
        validate(plan, signature, key.public_key(), state(ns, api(ns, "get", "deployment", TARGET)),
                 endpoint(), used, time.time())
        repaired = change(ns, broken, correct)
        require(repaired["template_digest"] == preview["template_digest"] == initial["template_digest"],
                "Unexpected repair")
        require(verify(ns, repaired, "repair") == healthy, "Business read did not recover")
        emit("verified", plan_id=plan["id"], effect="catalogue_read_only")
    finally:
        current = api(ns, "get", "namespace", ns)
        require(current["metadata"]["uid"] == created["metadata"]["uid"]
                and current["metadata"]["labels"][LABEL] == ns, "Namespace ownership changed")
        subprocess.run(K + ["delete", "namespace", ns, "--wait=false"], check=True, timeout=18,
                       stdout=subprocess.DEVNULL)
        for _ in range(30):
            result = subprocess.run(K + ["get", "namespace", ns, "--ignore-not-found", "-o", "name"],
                                    capture_output=True, timeout=18, check=True)
            if not result.stdout.strip():
                emit("cleanup", namespace=ns, removed=True)
                break
            time.sleep(2)
        else:
            raise RuntimeError("Check namespace removal")


if __name__ == "__main__":
    run()
