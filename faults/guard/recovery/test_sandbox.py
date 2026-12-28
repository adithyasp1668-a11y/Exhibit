"""Isolated integration tests. Temporary journal, fixture receipts, real Boutique gRPC binary."""
import base64
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import secrets
import subprocess
import threading
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi.testclient import TestClient
import grpc

import adapter as a
import observations as obs
import delivery
import journal as j
import retry

SKU = "v1:OLJCESPC7Z"
REV = "test-shipping:1"
ROOT = "/lab/v1"


def identifier():
    return str(uuid4())


def fixture(duration):
    p = j.plan(REV, duration)
    key = p["id"]
    j.approve(key, REV, "offline-fixture")
    for op in ("start", "cart", "paid", "shipping"):
        j.step("checkout", {"id": key, "trace": p["trace"], "step": op,
                             "ref": identifier() if op == "paid" else "", "cents": 2898})
    if duration:
        try:
            a.ship(key, p["trace"], SKU)
        except grpc.RpcError as exc:
            if exc.code() != grpc.StatusCode.FAILED_PRECONDITION:
                raise
        else:
            raise AssertionError("Expected rejection before dispatch")
        with j.transaction() as db:
            db.execute("UPDATE runs SET expires=? WHERE id=?", (time.time()-1, key))
    else:
        tracking = a.ship(key, p["trace"], SKU)
        j.step("checkout", {"id": key, "trace": p["trace"], "step": "confirmed",
                            "ref": tracking, "cents": 0})
    return j.inspect(key)


class ObservationTests(unittest.TestCase):
    def test_bounds_and_redaction(self):
        for service, seconds in ((".*", 10), ("frontend", 901), ("frontend", 0)):
            with self.assertRaises(obs.HTTPException):
                obs.collect(service, "readiness", 1000-seconds, 1000, 1000)
        def cluster(path, params):
            if path.endswith("events"):
                return {"metadata": {}, "items": [{"involvedObject": {
                    "kind":"Deployment", "namespace":"boutique", "name":"checkoutservice"},
                    "reason":"private", "message":"private", "lastTimestamp":obs.utc(990)}]}
            server = {"name":"server", "env":[{"name":"PAYMENT_SERVICE_ADDR", "value":"private"},
                                              {"name":"SHIPPING_SERVICE_ADDR", "value":"shippingservice:50051"}]}
            return {"spec":{"template":{"spec":{"containers":[server]}}}}
        def get(kind, end=1000):
            return obs.collect("checkoutservice", kind, 910, end, 1000, cluster=cluster)
        self.assertNotIn("private", str(get("events")) + str(get("config_diff")))
        self.assertEqual(get("events")[0]["reason"], "Other")
        changes = {r["dependency"]:r["changed"] for r in get("config_diff")}
        self.assertTrue(changes["paymentservice"])
        self.assertFalse(changes["shippingservice"])
        self.assertEqual(get("config_diff", 950), [])

    def test_separate_identity_and_scrape_times(self):
        client = TestClient(obs.app)
        params = dict(service="paymentservice", kind="restarts", window_start=obs.utc(time.time()-60),
                      window_end=obs.utc(time.time()))
        with patch.object(obs, "TOKEN") as token:
            token.read_text.return_value = "X"*40
            self.assertEqual(client.get(ROOT+"/observations", params=params).status_code, 401)
            with patch.object(obs, "collect", return_value=[]) as fetch:
                result = client.get(ROOT+"/observations", params=params, headers={"Authorization":"Bearer "+"X"*40})
                self.assertEqual(result.json()["items"], [])
                fetch.assert_called_once()
        self.assertEqual(client.get(ROOT+"/orders/"+identifier()).status_code, 404)
        def metrics(query, end):
            self.assertIn("paymentservice-", query)
            return [{"values":[[9, "1"], [12, "NaN"], [19, "2"]]}]
        self.assertEqual(obs.collect("paymentservice","restarts",10,20,20,metrics=metrics),
                         [dict(series=0, observed_at=obs.utc(19), value=2, unit="restarts_total")])


class ShippingSandbox(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        a.SECRETS = Path("/tmp/test-secrets")
        a.SECRETS.mkdir()
        cls.key = Ed25519PrivateKey.generate()
        (a.SECRETS / "APPROVAL_VERIFY_KEY").write_bytes(
            cls.key.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo))
        for role in ("LAB_READ_TOKEN", "LAB_EXEC_TOKEN"):
            (a.SECRETS / role).write_text(secrets.token_hex(32))
        cls.read = {"Authorization": "Bearer " + (a.SECRETS / "LAB_READ_TOKEN").read_text()}
        cls.execute = {"Authorization": "Bearer " + (a.SECRETS / "LAB_EXEC_TOKEN").read_text()}
        a.SHIPPING = "127.0.0.1:50051"
        j.init()
        cls.client = TestClient(a.start())
        threading.Thread(target=j.serve, daemon=True).start()
        for _ in range(100):
            if Path("/data/shipping/guard.sock").exists():
                break
            time.sleep(.05)
        Path("/run/exibit").symlink_to("/data/shipping")
        cls.service = subprocess.Popen(["/shipping"], stdout=subprocess.DEVNULL,
            env={**os.environ, "DISABLE_PROFILER": "1", "COLLECTOR_SERVICE_ADDR": "127.0.0.1:4317"})
        cls.addClassCleanup(cls.service.terminate)
        with grpc.insecure_channel(a.SHIPPING) as channel:
            grpc.channel_ready_future(channel).result(timeout=8)
        cls.control = fixture(0)

    def setUp(self):
        live = patch("adapter.live_revision", return_value=REV)
        self.health = live.start()
        self.addCleanup(live.stop)
        self.r = fixture(30)
        self.tx = self.r["id"]
        self.assertEqual(self.r["phase"], "rejected")
        self.body = dict(action_id=identifier(), kind="retry_shipping", environment_id=j.ENV,
                         target=dict(environment_id=j.ENV, namespace="boutique", service=j.SERVICE),
                         parameters=dict(transaction_id=self.tx, receipt_ref=self.r["receipt"],
                                         rejected_event_id=self.r["events"][-1]["event_id"], order_revision=5))

    def post(self, route, data, headers=None):
        return self.client.post(ROOT + route, json=data, headers=self.execute if headers is None else headers)

    def signed(self, body=None):
        body = body or self.body
        resp = self.post("/preview", body)
        self.assertEqual(resp.status_code, 200, resp.text)
        p = resp.json()
        request = {**body, "actor_id": identifier(), "approved_at": j.utc(time.time()),
                   **{k: p[k] for k in ("preview_ref", "target_revision", "plan_version", "expires_at")}}
        request["approval_assertion"] = base64.b64encode(self.key.sign(a.canonical(request))).decode()
        return request

    def test_real_rpc_and_replay_after_restart(self):
        request = self.signed()
        self.assertEqual(j.inspect(self.tx)["phase"], "rejected")
        response = self.post("/execute", request)
        self.assertEqual(response.status_code, 202, response.text)
        data = response.json()
        self.assertEqual(data["state"], "verified", data)
        self.assertEqual(data["result"]["shipment_count"], 1)
        self.assertTrue(data["result"]["confirmed"])
        self.assertEqual(data["result"]["payment_calls"], 1)
        self.assertEqual(data["result"]["receipt_ref"], self.r["receipt"])
        j.init()
        retry.init()
        self.assertEqual(self.post("/execute", request).json(), data)
        path = ROOT + "/operations/" + self.body["action_id"]
        self.assertEqual(self.client.get(path, headers=self.read).json(), data)
        after = j.inspect(self.tx)["events"]
        self.assertEqual(after[:5], self.r["events"])
        self.assertEqual([e["event_type"] for e in after[5:]],
                         ["SHIPPING_STARTED", "SHIPPING_SUCCEEDED", "ORDER_CONFIRMED"])
        self.assertTrue(all(delivery.valid(e, self.tx, i) for i,e in enumerate(after, 1)))
        self.assertEqual({e["trace_id"] for e in after[5:]}, {data["evidence_refs"][1]})
        self.assertNotEqual(after[-1]["trace_id"], self.r["trace"])
        self.assertEqual({e["retry_of"] for e in after[5:]}, {self.r["events"][-1]["event_id"]})
        self.assertEqual(self.post("/preview", dict(self.body, action_id=identifier())).status_code, 409)

    def test_two_competing_approvals(self):
        first = self.signed()
        second = self.signed(dict(self.body, action_id=identifier()))
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda body: self.post("/execute", body), [first, second]))
        self.assertEqual(sorted(r.status_code for r in results), [202, 409], [r.text for r in results])
        self.assertEqual(j.inspect(self.tx)["phase"], "confirmed")
        self.assertEqual(len(j.inspect(self.tx)["events"]), 8)

    def test_same_action_concurrent_and_unhealthy_before_execution(self):
        request = self.signed()
        self.health.side_effect = retry.Blocked("health gate failed")
        self.assertEqual(self.post("/execute", request).status_code, 409)
        self.assertIsNone(retry.operation(self.body["action_id"]))
        self.health.side_effect = None
        with patch("adapter.ship", wraps=a.ship) as send:
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(lambda body: self.post("/execute", body), [request, request]))
            self.assertEqual(send.call_count, 1)
        self.assertEqual([r.status_code for r in results], [202, 202])
        self.assertEqual(len({r.json()["operation_id"] for r in results}), 1)
        self.assertEqual(j.inspect(self.tx)["phase"], "confirmed")

    def test_lost_response_after_real_dispatch(self):
        request = self.signed()
        original = a.ship

        def lose_reply(*args):
            original(*args)
            raise grpc.RpcError()

        with patch("adapter.ship", side_effect=lose_reply) as send:
            response = self.post("/execute", request)
            self.assertEqual(response.status_code, 202, response.text)
            result = response.json()
            self.assertEqual(result["state"], "unknown")
            self.assertEqual(result["result"]["shipment_count"], 1)
            self.assertFalse(result["result"]["confirmed"])
            self.assertEqual(self.post("/execute", request).json(), result)
            self.assertEqual(send.call_count, 1)
            self.assertEqual(self.post("/preview", dict(self.body, action_id=identifier())).status_code, 409)

    def test_ambiguous_before_reply(self):
        request = self.signed()
        with patch("adapter.ship", side_effect=grpc.RpcError()):
            result = self.post("/execute", request).json()
        self.assertEqual(result["state"], "unknown")
        self.assertIsNone(result["result"]["shipment_count"])
        self.assertEqual(j.inspect(self.tx)["events"][-1]["event_type"], "SHIPPING_OUTCOME_UNKNOWN")

    def test_uncertain_dispatch_blocks_second_approval_and_fresh_preview(self):
        # Two tabs signed different actions on the same rejected order before either ran.
        first = self.signed()
        second = self.signed(dict(self.body, action_id=identifier()))
        with patch("adapter.ship", side_effect=grpc.RpcError()) as send:
            response = self.post("/execute", first)
            self.assertEqual(response.status_code, 202)
            self.assertEqual(response.json()["state"], "unknown")
            snapshot = j.inspect(self.tx)["events"]
            self.assertEqual(snapshot[-1]["event_type"], "SHIPPING_OUTCOME_UNKNOWN")
            # Reopen storage as after a process restart. Never infer zero from an absent reply.
            retry.init()
            self.assertEqual(self.post("/execute", first).json(), response.json())
            self.assertEqual(self.post("/execute", second).status_code, 409)
            self.assertEqual(self.post("/preview", dict(self.body, action_id=identifier())).status_code, 409)
            self.assertIsNone(retry.operation(second["action_id"]))
            self.assertEqual(send.call_count, 1)
            self.assertEqual(j.inspect(self.tx)["events"], snapshot)
            with j.transaction() as db:
                state = retry.order(db, self.tx)
            self.assertEqual(state["payment_calls"], 1)
            self.assertEqual(state["dispatch_state"], "unknown")
            self.assertIsNone(state["shipment_count"])

    def test_invalid_permissions_and_signature(self):
        self.assertEqual(self.post("/preview", self.body, self.read).status_code, 401)
        self.assertEqual(self.post("/preview", dict(self.body, kind="charge")).status_code, 422)
        self.assertEqual(self.post("/preview", dict(self.body, url="other")).status_code, 422)
        self.assertEqual(self.client.get(ROOT + "/orders/" + self.tx, headers=self.execute).status_code, 401)
        request = self.signed()
        self.assertEqual(self.post("/execute", dict(request, actor_id=identifier())).status_code, 403)
        self.assertEqual(self.post("/execute", dict(request, approval_assertion="bad")).status_code, 403)
        self.assertEqual(j.inspect(self.tx)["phase"], "rejected")

    def test_expiry_revision_and_evidence_drift(self):
        request = self.signed()
        with patch("retry.time.time", return_value=time.time()+200):
            self.assertEqual(self.post("/execute", request).status_code, 409)
        self.health.return_value = "changed"
        self.assertEqual(self.post("/execute", request).status_code, 409)
        self.health.return_value = REV
        with j.transaction() as db:
            db.execute("UPDATE retained_shipping SET fixture='v1:CHANGED1' WHERE id=?", (self.tx,))
        self.assertEqual(self.post("/execute", request).status_code, 409)
        with j.transaction() as db:
            db.execute("DELETE FROM retained_shipping WHERE id=?", (self.tx,))
        self.assertEqual(self.post("/preview", dict(self.body, action_id=identifier())).status_code, 409)
        self.assertIsNone(j.inspect(self.tx)["tracking"])

    def test_gaps_and_mismatch(self):
        for field, value in (("order_revision", 4), ("receipt_ref", identifier()),
                             ("rejected_event_id", identifier())):
            invalid = dict(self.body, parameters={**self.body["parameters"], field: value})
            self.assertEqual(self.post("/preview", invalid).status_code, 409)
        request = self.signed()
        with j.transaction() as db:
            db.execute("DELETE FROM events WHERE id=? AND sequence=2", (self.tx,))
        self.assertEqual(self.post("/execute", request).status_code, 409)
