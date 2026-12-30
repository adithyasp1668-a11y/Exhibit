"""Offline regression checks for the Windows lab doctor."""
from datetime import datetime, timezone
import io
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import diagnostics as d


class DiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.targets = [dict(scrapePool=name, health="up", lastScrape=self.now.isoformat())
                        for name in sorted(d.JOBS)]

    def test_ready_pods_cannot_hide_scrape_failure(self):
        self.assertTrue(d.targets(self.targets, self.now.timestamp())[0])
        bad = dict(self.targets[0], scrapePool="kube-state-metrics", health="down")
        ok, data = d.targets([*self.targets, bad], self.now.timestamp())
        self.assertFalse(ok)
        self.assertEqual(data["unavailable"], ["kube-state-metrics"])

    def test_stale_and_missing_scrapes(self):
        for rows, now in [(self.targets[:-1], self.now.timestamp()),
                          (self.targets, self.now.timestamp()+46), ([], self.now.timestamp())]:
            self.assertFalse(d.targets(rows, now)[0])

    def test_unrelated_workload_does_not_replace_missing_shipping(self):
        names = (d.EXPECTED["boutique"] - {"shippingservice"}) | {"other"}
        rows = [dict(metadata={"name": n}, spec={"replicas": 1}, status={"readyReplicas": 1})
                for n in names]
        ok, data = d.deployments("boutique", rows)
        self.assertFalse(ok)
        self.assertEqual(data["unready"], ["shippingservice"])

    def test_alert_labels_are_allowlisted(self):
        rows = [{"labels": {"alertname": "BoutiqueHighErrorRate", "service": "paymentservice"}},
                {"labels": {"alertname": "private", "service": "private", "token": "private"}}]
        ok, data = d.alert_summary(rows)
        self.assertFalse(ok)
        self.assertNotIn("private", str(data))
        self.assertIn("BoutiqueHighErrorRate/paymentservice", data["issues"])
        self.assertTrue(d.alert_summary([])[0])

    def test_unreachable_session_fails_closed_without_sending_auth(self):
        output = io.StringIO()
        with TemporaryDirectory() as folder, redirect_stdout(output), patch.object(
                d.httpx.Client, "get", side_effect=OSError("private")) as get:
            self.assertEqual(d.report("status", True, Path(folder), [], False), 1)
            self.assertTrue(all(not call.kwargs["headers"] for call in get.call_args_list))
        self.assertNotIn("private", output.getvalue())
        self.assertFalse(json.loads(output.getvalue())["ok"])


if __name__ == "__main__":
    unittest.main()
