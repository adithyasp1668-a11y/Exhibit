"""Read-only check of the observer transformations against the current lab.

Read the real data on the host. Pass only the allowed input fields to an
offline container running the same observer code as the optional deployment.
"""
import json
from pathlib import Path
import shutil
import subprocess
import time
from urllib.parse import urlencode
from urllib.request import urlopen

K = [shutil.which("kubectl") or str(Path.home()/".local/bin/kubectl"),
     "--context", "kind-exibit-lab", "-n", "boutique", "--request-timeout=10s"]


def get(*args):
    return json.loads(subprocess.check_output(K + ["get", *args, "-o", "json"]))


def run():
    now = time.time()
    samples = {}
    for kind, selector in (
        ("readiness", 'kube_deployment_status_replicas_available{namespace="boutique",deployment="checkoutservice"}'),
        ("restarts", 'kube_pod_container_status_restarts_total{namespace="boutique",pod=~"checkoutservice-[a-z0-9]+-[a-z0-9]+"}')):
        query = selector+"[121s]"
        url = "http://127.0.0.1:9090/api/v1/query?"+urlencode({"query":query,"time":now})
        with urlopen(url, timeout=5) as response:
            samples[query] = [{"values":r["values"]} for r in json.load(response)["data"]["result"]]
    dep = get("deployment","checkoutservice")
    server, = [c for c in dep["spec"]["template"]["spec"]["containers"] if c["name"] == "server"]
    env = [{"name":e["name"],"value":e.get("value")} for e in server["env"] if e["name"] in {
        "CART_SERVICE_ADDR","PAYMENT_SERVICE_ADDR","CURRENCY_SERVICE_ADDR","SHIPPING_SERVICE_ADDR",
        "EMAIL_SERVICE_ADDR","PRODUCT_CATALOG_SERVICE_ADDR"}]
    raw = get("events","--field-selector=involvedObject.kind=Deployment,involvedObject.name=checkoutservice")
    events = [{k:e[k] for k in ("involvedObject","lastTimestamp","eventTime","reason","type","series")
               if k in e} for e in raw["items"]]
    process = subprocess.run(["docker","run","--rm","-i","--network","none","--read-only","--cap-drop","ALL",
                              "exibit-recovery:lab","python","-B","-c",CHECK],
                             input=json.dumps([now, samples, env, events]),text=True,timeout=35)
    process.check_returncode()


CHECK = """
import sys,json
import observations as o
now,samples,env,events = json.load(sys.stdin)
def cluster(path, params):
    if path.endswith("events"):
        return {"metadata":{}, "items":events}
    return {"spec":{"template":{"spec":{"containers":[{"name":"server","env":env}]}}}}
for kind in ("readiness","restarts","events","config_diff"):
    items=o.collect("checkoutservice",kind,now-120,now,now,lambda q,t:samples[q],cluster)
    if kind in ("readiness","restarts"):
        assert items and len(items)>=2 and all(x["value"]>=0 for x in items)
    if kind=="config_diff":
        assert len(items)==6 and all(not x["changed"] for x in items), "check checkout endpoint drift"
    print("PASS",kind,len(items),"items")
"""

if __name__ == "__main__":
    run()
