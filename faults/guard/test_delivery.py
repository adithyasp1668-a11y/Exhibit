"""Offline tests with SQLite and an isolated HTTP sink. No Kubernetes or purchases."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

import delivery as d
import journal as j
from verify_delivery import local_sink


class DeliveryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "orders.db"
        root = patch.object(j, "ROOT", self.root)
        root.start()
        self.addCleanup(root.stop)
        j.init()
        d.initialize(self.path)
        self.order = self.create_order()
        self.origin = "https://example.invalid"
        self.token = "test-credential-only"

    def create_order(self):
        run = j.plan("test", 0)
        key = run["id"]
        j.approve(key, "test", "operator")
        for op in ("start", "cart", "declined"):
            j.step("checkout", dict(id=key, trace=run["trace"], step=op, ref="", cents=500))
        return j.inspect(key)

    def send(self):
        return d.deliver_one(self.path, self.origin, self.token)

    def test_restart_does_not_resend_acked_events(self):
        with local_sink(self.root / "sink", self.token, lose_ack=False) as self.origin:
            for _ in range(3):
                self.assertTrue(self.send())
            d.initialize(self.path)
            self.assertFalse(self.send())
            self.assertEqual(d.status(self.path, self.origin)["counts"], {"acked": 3})
            self.assertEqual(d.status(self.path, "https://other.invalid")["counts"], {"waiting": 3})

    def test_faulty_ack_or_redirect_never_completes_delivery(self):
        first = self.order["events"][0]
        with patch("delivery.http.client.HTTPSConnection") as client:
            resp = client.return_value.getresponse.return_value
            for code, ack in ((202, {}), (202, {"event_id": "wrong", "duplicate": True}),
                              (202, {"event_id": first["event_id"], "duplicate": 1}),
                              (200, {}), (301, {}), (503, {})):
                resp.status = code
                resp.read.return_value = json.dumps(ack).encode()
                self.assertEqual(d.post(self.origin, self.token, first)[0], "retry")
            self.assertEqual(client.return_value.request.call_count, 6)

    def test_conflict_blocks_only_its_order(self):
        second = self.create_order()
        with patch("delivery.post", side_effect=[("quarantined", "http_409")] +
                   [("acked", "accepted")]*3) as post:
            while self.send():
                pass
            sent = [call.args[2]["transaction_id"] for call in post.call_args_list]
            self.assertEqual(sent, [self.order["id"]] + [second["id"]]*3)
            self.assertEqual(d.status(self.path, self.origin)["counts"],
                             {"quarantined": 1, "waiting": 2, "acked": 3})

    def test_retry_backoff_and_abandoned_lease(self):
        with patch("delivery.time.time", return_value=100), patch("delivery.post", return_value=("retry", "transport")):
            self.assertTrue(self.send())
            self.assertFalse(self.send())
        with patch("delivery.time.time", return_value=103), patch("delivery.post", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.send()
        d.initialize(self.path)
        with patch("delivery.post", return_value=("acked", "duplicate")) as post:
            with patch("delivery.time.time", return_value=105):
                self.assertFalse(self.send())
            with patch("delivery.time.time", return_value=134):
                self.assertTrue(self.send())
                self.assertEqual(post.call_args.args[2]["event_id"], self.order["events"][0]["event_id"])

    def test_gap_holds_later_events(self):
        with d.write(self.path) as db:
            db.execute("DELETE FROM events WHERE sequence=2")
        with patch("delivery.post", return_value=("acked", "accepted")):
            self.assertTrue(self.send())
            self.assertFalse(self.send())
        self.assertEqual(d.status(self.path, self.origin)["orders_with_gaps"], 1)

    def test_private_or_malformed_fields_fail_closed(self):
        first = self.order["events"][0]
        for change in ({"actor": "test"}, {"trace_id": "oops"}, {"sequence": True},
                       {"receipt_ref": str(uuid4())}, {"environment_id": "other"},
                       {"reason_code": "private operator text"}):
            self.assertFalse(d.valid(dict(first, **change), self.order["id"], 1))
        with d.write(self.path) as db:
            db.execute("UPDATE events SET body=? WHERE sequence=1",
                       (json.dumps(dict(first, scenario="private")),))
        with patch("delivery.post") as post:
            self.assertTrue(self.send())
            self.assertFalse(self.send())
            post.assert_not_called()
        self.assertEqual(d.status(self.path, self.origin)["results"], {"invalid_event": 1})

    def test_private_destination(self):
        for url in ("http://remote.test", "https://user@remote.test", "https://remote.test/foo",
                    "https://remote.test?q=x"):
            with self.assertRaises(ValueError):
                d.destination(url)
        with patch.object(d, "CONFIG", self.root):
            self.assertEqual(d.config(), (None, None))
