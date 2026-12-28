"""Single-machine demo. Keep private state outside the Git root. No order creation or approvals."""
import argparse
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import time

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/"backend"))
from faults.guard import delivery

API = "http://127.0.0.1:8000"
STATE = ROOT.parent/".work"/"local-integration"
READ = """import sqlite3, hashlib, sys
db=sqlite3.connect('file:/data/orders.db?mode=ro',uri=True)
db.execute('BEGIN')
def digest(body):
    return hashlib.sha256(body.encode()).hexdigest()
after = int(sys.argv[1])
if after:
    marker = db.execute('SELECT body FROM events WHERE rowid=?', (after,)).fetchone()
    if not marker or digest(marker[0]) != sys.argv[2]:
        after = 0
for row, body in db.execute('SELECT rowid,body FROM events WHERE rowid>? ORDER BY rowid', (after,)):
    print(row, digest(body), body)
"""


def identity():
    STATE.mkdir(exist_ok=True, parents=True,mode=0o700)
    path = STATE/"access.json"
    if not path.exists():
        with open(path,"x",opener=lambda p,f: os.open(p,f,0o600)) as f:
            json.dump(dict(operator=secrets.token_urlsafe(32),sender=secrets.token_urlsafe(32)),f)
    credentials = json.loads(path.read_text())
    alert_key = STATE/"alertmanager.token"
    if not alert_key.exists():
        with open(alert_key, "x", opener=lambda p, f: os.open(p, f, 0o600)) as handle:
            handle.write(secrets.token_urlsafe(32))
    credentials["alerts"] = alert_key.read_text().strip()
    return credentials


def snapshot(cursor):
    kube = (["wsl.exe","-d","Ubuntu-24.04","--exec","bash","-lc",
             'export PATH="$HOME/.local/bin:$PATH"; exec kubectl "$@"',"kubectl"]
            if os.name=="nt" else [shutil.which("kubectl") or str(Path.home()/".local/bin/kubectl")])
    cmd = kube+["--context","kind-exibit-lab","-n","boutique","exec","-i","deploy/exibit-journal",
                "-c","journal","--","python","-B","-",str(cursor[0]),cursor[1]]
    result = subprocess.run(cmd,input=READ.encode(),capture_output=True,timeout=20,check=True)
    for line in result.stdout.splitlines():
        row, digest, body = line.split(b" ", 2)
        yield (int(row), digest.decode("ascii")), json.loads(body)


def sync(tokens,cursor):
    accepted = duplicates = 0
    for marker, event in snapshot(cursor):
        if not delivery.valid(event,event["transaction_id"],event["sequence"]):
            raise RuntimeError("Invalid source event")
        status,reason = delivery.post(API,tokens["sender"],event)
        if status!="acked":
            raise RuntimeError("Intake refused event: "+reason)
        # Advance only after the authenticated intake acknowledges this event.
        cursor[:] = marker
        accepted += reason=="accepted"
        duplicates += reason=="duplicate"
    print("Journal row",cursor[0],"new",accepted,"duplicates",duplicates,flush=True)
    # Mirror both firing and resolved receipts through authenticated v1 intake.
    with httpx.Client(trust_env=False,timeout=8) as client:
        receipts=client.get("http://127.0.0.1:18000/deliveries").raise_for_status().json()
        alerts=[dict(status=r["status"],labels=r["labels"],annotations=r["annotations"],
                     startsAt=r["started"],endsAt=r.get("ended") or None,fingerprint=r["fingerprint"]) for r in reversed(receipts)
                if r["environment"]=="exibit-lab"]
        if alerts:
            result=client.post(API+"/api/v1/alerts/webhook", headers={"Authorization":"Bearer "+tokens["alerts"]}, json={"alerts":alerts}).raise_for_status().json()
            print("Alerts received",len(alerts),"new incidents",len(result["created"]),flush=True)


def check(tokens):
    with httpx.Client(base_url=API,trust_env=False,timeout=60,
                      headers={"Authorization":"Bearer "+tokens["operator"]}) as client:
        ledger=client.get("/api/v1/orders").raise_for_status().json()
        print("Orders",len(ledger["items"]),"exposure in USD cents",ledger["exposure_minor"])
        graph=client.get("/api/v1/services").raise_for_status().json()
        print("Recent traces",graph["trace_count"],"service edges",len(graph["edges"]))
        readings=client.get("/api/health/checkoutservice").raise_for_status().json()["metrics"]
        print("Metric states",{k:v["status"] for k,v in readings.items()})
        if not graph["edges"] or not ledger["items"] or any(v["status"]!="ok" for v in readings.values()):
            raise RuntimeError("Expected live traces, all checkout metrics and journal events")
        for item in ledger["items"]:
            if item["incident_id"]:
                client.get("/api/incidents/"+item["incident_id"]).raise_for_status()
                print("Linked case",item["state"],"payments",item["payment_count"],"shipments",item["shipment_count"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=["api","sync","watch","check"])
    args=p.parse_args()
    credentials=identity()
    if args.mode=="api":
        import uvicorn
        from dotenv import load_dotenv
        load_dotenv(STATE/".env")
        if os.getenv("GEMINI_API_KEY"):
            os.environ.setdefault("GOOGLE_API_KEY",os.environ["GEMINI_API_KEY"])
        elif os.getenv("GOOGLE_API_KEY"):
            os.environ["GEMINI_API_KEY"]=os.environ["GOOGLE_API_KEY"]
        if os.getenv("GEMINI_RPM") and os.getenv("GEMINI_DAILY"):
            sys.path.append(str(ROOT/"member3"))
            from intelligence.quota import configure
            configure(int(os.environ["GEMINI_RPM"]),int(os.environ["GEMINI_DAILY"]))
        if (STATE/"adapter.json").exists():
            os.environ.update(json.loads((STATE/"adapter.json").read_text()))
        os.environ.update(EXIBIT_LAB="1",K8S_NAMESPACE="boutique",EXHIBIT_SIMULATOR_URL="",
                          EXHIBIT_DB_PATH=str(STATE/"demo.db"),EVENT_TOKEN=credentials["sender"],
                          ALERTMANAGER_TOKEN=credentials["alerts"],
                          # Sign-in only works from this address. localhost:3000 is a different one.
                          FRONTEND_ORIGIN="http://127.0.0.1:3000",
                          EXHIBIT_REVIEWERS="operator:"+credentials["operator"])
        for key,port in (("PROMETHEUS",9090),("LOKI",3100),("JAEGER",16686)):
            os.environ[key+"_URL"]=f"http://127.0.0.1:{port}"
        if os.getenv("EXIBIT_MANAGED_SYNC") == "1":
            # The supervisor owns stdin. Allow in-flight HTTP calls to drain on stop.
            import threading
            server = uvicorn.Server(uvicorn.Config("app.main:app", host="127.0.0.1",
                                                    port=8000, access_log=False))
            def stop_on_eof():
                os.read(0, 1)
                server.should_exit = True
            threading.Thread(target=stop_on_eof, daemon=True).start()
            server.run()
        else:
            uvicorn.run("app.main:app",host="127.0.0.1",port=8000,access_log=False)
    elif args.mode=="check":
        check(credentials)
    elif args.mode=="sync":
        sync(credentials,[0,"initial"])
    else:
        cursor=[0,"initial"]
        while True:
            try:
                sync(credentials,cursor)
                if os.getenv("EXIBIT_MANAGED_SYNC") == "1":
                    (STATE/"sync.ok").touch()
            except (httpx.HTTPError,RuntimeError,subprocess.SubprocessError,OSError,ValueError,KeyError) as e:
                if os.getenv("EXIBIT_MANAGED_SYNC") == "1":
                    (STATE/"sync.ok").unlink(missing_ok=True)
                print("Sync interrupted",type(e).__name__,flush=True)
            time.sleep(10)
