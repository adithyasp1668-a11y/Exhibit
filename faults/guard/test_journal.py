import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

import journal as j


class Safety(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = patch.object(j, "ROOT", Path(tmp.name))
        root.start()
        self.addCleanup(root.stop)
        j.init()

    def send(self, op, ref="", trace=None, role=None):
        role = role or ("shipping" if op in ("dispatch", "shipped") else "checkout")
        return j.step(role, dict(id=self.key, trace=trace or self.trace, step=op, ref=ref, cents=2500))

    def begin(self, duration):
        p = j.plan("rev", duration)
        self.key, self.trace = p["id"], p["trace"]
        j.approve(self.key, "rev", "test")
        self.send("start")
        self.send("cart")
        self.send("paid", str(uuid.uuid4()))
        self.send("shipping")

    def baseline(self):
        self.begin(0)
        self.assertEqual(self.send("dispatch"), 204)
        tracking = "A1-" + uuid.uuid4().hex
        self.send("shipped", tracking)
        self.send("confirmed", tracking)
        self.assertEqual(j.inspect(self.key)["phase"], "confirmed")

    def test_only_once_and_before_dispatch(self):
        self.baseline()
        self.begin(60)
        with self.assertRaises(ValueError):
            self.send("dispatch", trace="0"*32)
        with self.assertRaises(ValueError):
            self.send("dispatch", role="checkout")
        self.assertEqual(self.send("dispatch"), 409)
        self.send("unknown")
        j.init()
        with self.assertRaises(ValueError):
            self.send("dispatch")
        with self.assertRaises(ValueError):
            self.send("start")
        result = j.inspect(self.key)
        self.assertFalse(result["active"])
        self.assertIsNone(result["tracking"])
        self.assertEqual([e["sequence"] for e in result["events"]], [1,2,3,4,5])
        self.assertEqual(result["events"][-1]["dispatch_state"], "rejected_before_dispatch")

    def test_approval_and_scope(self):
        for seconds in (-1, 29, 301):
            with self.assertRaises(ValueError):
                j.plan("rev", seconds)
        p = j.plan("rev", 60)
        self.key, self.trace = p["id"], p["trace"]
        with self.assertRaises(ValueError):
            self.send("start")
        with self.assertRaises(ValueError):
            j.approve(self.key, "rev", "test")  # no healthy baseline
        self.baseline()
        with self.assertRaises(ValueError):
            j.approve(p["id"], "changed", "test")
        with patch("journal.time.time", return_value=p["created"]+181), self.assertRaises(ValueError):
            j.approve(p["id"], "rev", "test")

    def test_decline_and_ambiguous_payment_cannot_ship(self):
        for op in ("declined", "payment_unknown"):
            p = j.plan("rev", 0)
            self.key, self.trace = p["id"], p["trace"]
            j.approve(self.key, "rev", "test")
            self.send("start")
            self.send("cart")
            self.send(op)
            for invalid in ("start", "paid", "shipping", "dispatch"):
                with self.assertRaises(ValueError):
                    self.send(invalid)
            result = j.inspect(self.key)
            self.assertIsNone(result["receipt"])
            self.assertEqual(result["phase"], op)
            last = result["events"][-1]
            if op == "declined":
                self.assertEqual(last["event_type"], "PAYMENT_FAILED")
                self.assertEqual(last["reason_code"], "PAYMENT_DECLINED")
            else:
                self.assertEqual(last["event_type"], "CART_VALIDATED")

    def test_expired_window_does_not_reject(self):
        self.baseline()
        self.begin(60)
        with patch("journal.time.time", return_value=j.inspect(self.key)["expires"]):
            self.assertEqual(self.send("dispatch"), 204)
        with self.assertRaises(ValueError):
            self.send("dispatch")
        self.send("unknown")
        self.assertEqual(j.inspect(self.key)["events"][-1]["dispatch_state"], "unknown")

    def test_independent_control(self):
        self.baseline()
        self.begin(60)
        target = self.key
        self.baseline()
        self.assertTrue(j.inspect(target)["active"])
        with self.assertRaises(ValueError):
            j.approve(target, "rev", "test")
