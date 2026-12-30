"""Run via check.sh inside a network-isolated shipping sandbox."""
import os
from pathlib import Path
import secrets
import unittest
from unittest.mock import patch
from uuid import uuid4

from cryptography.hazmat.primitives.serialization import Encoding, PrivateFormat, NoEncryption
from fastapi.testclient import TestClient
import test_sandbox as fixture
from app.factory import create_app
from app.store import CaseStore


class Bridge(fixture.ShippingSandbox):
    def test_bridge(self):
        token, reviewer = secrets.token_hex(32), secrets.token_hex(32)
        signing = Path("/tmp/private")
        signing.write_bytes(self.key.private_bytes(Encoding.PEM,PrivateFormat.PKCS8,NoEncryption()))
        os.environ.update(EVENT_TOKEN=token, EXHIBIT_REVIEWERS="operator:"+reviewer,
                          LAB_READ_TOKEN=self.read["Authorization"][7:],LAB_EXEC_TOKEN=self.execute["Authorization"][7:],
                          LAB_ADAPTER_URL="http://127.0.0.1:8765",APPROVAL_SIGNING_KEY_FILE=str(signing))
        client = TestClient(create_app(store=CaseStore("/tmp/purchases.db")))
        base = "/api/v1/orders"
        headers = {"Authorization":"Bearer "+reviewer}
        def send(e, code=202):
            res = client.post("/api/v1/transactions/events", json=e,
                       headers={"Authorization":"Bearer "+token,"Idempotency-Key":e["event_id"]})
            self.assertEqual(res.status_code,code,res.text)
            return res.json()
        def orders():
            return client.get(base,headers=headers).json()
        self.assertEqual(client.get(base).status_code,401)
        for row in (self.control,self.r):
            for event in row["events"]:
                self.assertFalse(send(event)["duplicate"])
                self.assertTrue(send(event)["duplicate"])
        self.assertEqual(orders()["exposure_minor"],2898)
        self.assertEqual(orders()["affected"],1)
        self.assertEqual(len(orders()["items"]),2)
        paths = []
        def route(method,url,**kwargs):
            from urllib.parse import urlsplit
            path = urlsplit(url).path
            paths.append(path)
            return self.client.request(method,path,headers=kwargs["headers"],json=kwargs["json"])
        def post(path, body, key=None):
            return client.post("/api/v1/"+path,json=body,headers={**headers,"Idempotency-Key":key or str(uuid4())})
        # Member 3's analysis is not part of this image. A person still has to review the cause.
        async def finding(*args):
            return {"lead_id":"fixture"}, []
        with patch("app.shipping.httpx.request",side_effect=route), patch("app.investigations.investigate",finding):
            case, = [o["incident_id"] for o in orders()["items"] if o["transaction_id"]==self.tx]
            wanted = dict(kind="retry_shipping",environment_id="exibit-lab",target=self.body["target"],
                          parameters=self.body["parameters"],incident_id=case,evidence_version=1,review_id="none")
            self.assertEqual(post("actions/dry-run",wanted).status_code,409)
            self.assertEqual(post("incidents/"+case+"/investigate",dict(evidence_version=1)).status_code,202)
            review = post("incidents/"+case+"/review",dict(evidence_version=1,decision="confirm",
                                                          reason="Verified rejection and receipt"))
            self.assertEqual(review.status_code,200,review.text)
            wanted["review_id"] = review.json()["review_id"]
            self.assertEqual(post("actions/dry-run",{**wanted,"evidence_version":2}).status_code,409)
            plan = post("actions/dry-run",wanted)
            self.assertEqual(plan.status_code,200,plan.text)
            url = "/api/v1/actions/"+plan.json()["action_id"]
            action, version, key = "actions/"+plan.json()["action_id"], dict(plan_version=1), str(uuid4())
            self.assertEqual(post(action+"/execute",version).status_code,403)
            decision = dict(version,reason="Verified rejection and receipt")
            self.assertEqual(post(action+"/approve",decision).status_code,200)
            for _ in range(2):
                result = post(action+"/execute",version,key)
                self.assertEqual(result.status_code,202,result.text)
            self.assertEqual(paths.count("/lab/v1/execute"),1)
            self.assertEqual(client.post(url+"/verify",headers=headers).status_code,409)
            self.assertEqual(orders()["exposure_minor"],2898)
            for event in fixture.j.inspect(self.tx)["events"][5:]:
                send(event)
            self.assertEqual(orders()["exposure_minor"],2898)
            result = client.post(url+"/verify",headers=headers)
            self.assertEqual(result.status_code,200,result.text)
            self.assertEqual(orders()["recovered_minor"],2898)
            self.assertEqual(orders()["exposure_minor"],0)
            recovered, = [o for o in orders()["items"] if o["state"]=="recovered"]
            self.assertEqual((recovered["payment_count"],recovered["shipment_count"]),(1,1))
            send({**self.r["events"][-1],"amount_minor":2999},409)
            self.assertEqual(orders()["recovered_minor"],0)

if __name__=="__main__":
    unittest.main(defaultTest="Bridge.test_bridge")
