"""Run via check.sh inside a network-isolated shipping sandbox."""
import os
from pathlib import Path
import secrets
import unittest
from unittest.mock import patch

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
        with patch("app.shipping.httpx.request",side_effect=route):
            order = base+"/"+self.tx
            plan = client.post(order+"/preview",headers=headers).json()
            self.assertIn("action_id",plan,plan)
            url = order+"/actions/"+plan["action_id"]
            auth = {**headers,"Idempotency-Key":plan["action_id"]}
            self.assertEqual(client.post(url+"/execute",headers=auth).status_code,403)
            decision = dict(preview_ref=plan["preview_ref"],target_revision=plan["target_revision"],
                            reason="Verified rejection and receipt",accept_rejection=True)
            bad = {**decision,"target_revision":"stale"}
            self.assertEqual(client.post(url+"/approve",json=bad,headers=headers).status_code,409)
            self.assertEqual(client.post(url+"/approve",json=decision,headers=headers).status_code,200)
            for _ in range(2):
                result = client.post(url+"/execute",headers=auth)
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
