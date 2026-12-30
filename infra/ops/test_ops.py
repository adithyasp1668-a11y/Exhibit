import json
import unittest
from unittest.mock import patch

import benchmark as b
import evidence
import report
import telemetry as t

ID = "a"*32
NOW = 1_700_000_000


def fixture(port, path, **params):
    if port == 9090:
        jobs = t.JOBS if params["query"].startswith("up ") else ["metric"]
        rows = [{"metric": {"job": job}, "value": [NOW, "1"]} for job in jobs]
        return {"status": "success", "data": {"result": rows}}
    if port == 3100:
        return {"status": "success", "data": {"result": [{
            "stream": dict(namespace="boutique", environment_id="exibit-lab",
                           severity="info", service="checkoutservice", private="NEVER_PRINT"),
            "values": [[str(NOW*10**9), "operation=PlaceOrder outcome=started severity=info trace_id="+ID]]
        }]}}
    if port == 16686:
        return {"data": [dict(traceID=ID, processes={"p": {"serviceName": "checkoutservice"}},
                              spans=[dict(processID="p", operationName="NEVER_PRINT/PlaceOrder",
                                          startTime=NOW*10**6, duration=12000,
                                          tags=[dict(key="span.kind", value="server"),
                                                dict(key="private", value="NEVER_PRINT")])])]}
    if port == 18000:
        return []
    raise AssertionError()


class Ops(unittest.TestCase):
    @patch.object(t, "get", side_effect=fixture)
    def test_correlation_without_raw_ids(self, get):
        doc = evidence.snapshot(NOW)
        self.assertTrue(doc["complete"])
        for name in ("traces", "logs"):
            self.assertEqual(doc["sections"][name]["rows"][0]["trace"], "T1")
        for text in (json.dumps(doc), report.render(doc)):
            self.assertNotIn("NEVER_PRINT", text)
            self.assertNotIn(ID, text)
        self.assertEqual(doc["sections"]["alerts"]["state"], "empty")

    def test_missing_not_zero(self):
        def partial(port, path, **params):
            if port == 3100:
                raise TimeoutError("NEVER_PRINT")
            data = fixture(port, path, **params)
            if port == 9090:
                if params["query"].startswith("up "):
                    data["data"]["result"].pop()
                else:
                    data["data"]["result"][0]["value"][1] = "NaN"
            return data
        with patch.object(t, "get", side_effect=partial):
            doc = evidence.snapshot(NOW)
        self.assertFalse(doc["complete"])
        self.assertNotIn("NEVER_PRINT", json.dumps(doc))
        self.assertEqual(doc["sections"]["targets"]["state"], "partial")
        self.assertEqual(doc["sections"]["logs"]["state"], "unavailable")
        self.assertIsNone(doc["sections"]["metrics"]["rows"][0]["value"])

    def test_malformed_log_is_not_exported(self):
        data = fixture(3100, "")
        data["data"]["result"][0]["values"][0][1] += " secret=NEVER_PRINT"
        with patch.object(t, "get", return_value=data):
            result = t.measure(lambda: t.logs(NOW))
        self.assertEqual(result["state"], "unavailable")
        self.assertEqual(result["rows"], [])

    def test_trace_filter(self):
        with patch.object(t, "get", side_effect=fixture):
            self.assertEqual(t.logs(NOW, "b"*32), [])
            with self.assertRaises(ValueError):
                t.traces(NOW, "b"*32)
            with self.assertRaises(ValueError):
                t.logs(NOW, 'bad" |=')

    def test_escapes_html(self):
        self.assertEqual(report.cell("<script>"), "&lt;script&gt;")

    def test_percentile_requires_samples(self):
        self.assertIsNone(b.summarize("a", [None, 1], 2)["p95"])
        self.assertEqual(b.summarize("a", range(1,21), 20)["p95"], 19)
        self.assertIsNone(b.summarize("a", [None], 1)["median"])

    def test_outage_counts_as_attempt(self):
        with patch.object(t, "get", side_effect=TimeoutError):
            doc = b.build([b.sample()], None)
        self.assertFalse(doc["complete"])
        for row in doc["sections"]["source_coverage"]["rows"]:
            self.assertEqual((row["usable"], row["attempted"]), (0,1))

    def test_alert_latency_requires_one_consistent_window(self):
        types = ["CHECKOUT_STARTED", "CART_VALIDATED", "PAYMENT_SUCCEEDED",
                 "SHIPPING_STARTED", "SHIPPING_REJECTED"]
        proof = dict(transaction_id="order", trace_id=ID, window_expired=True,
                     events=[dict(event_type=kind, sequence=i, observed_at=t.utc(NOW),
                                  dispatch_state="rejected_before_dispatch", transaction_id="order", trace_id=ID)
                             for i, kind in enumerate(types, 1)],
                     calls={"ShipOrder": {"client_error": True}},
                     alert_window=[dict(fingerprint="same", status=state, started=t.utc(NOW+8),
                                        received=t.utc(NOW+delay)) for state,delay in
                                   (("firing", 14), ("resolved", 60))])
        self.assertEqual(b.timing(proof)["rejection_to_receipt_s"], 14)
        proof["alert_window"][1]["fingerprint"] = "different"
        with self.assertRaises(ValueError):
            b.timing(proof)
        proof["alert_window"][1]["fingerprint"] = "same"
        proof["alert_window"][0]["received"] = t.utc(NOW-2)
        with self.assertRaises(ValueError):
            b.timing(proof)


if __name__ == "__main__":
    unittest.main()
