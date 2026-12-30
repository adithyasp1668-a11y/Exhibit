"""Exercise the exact read-only journal query against a disposable SQLite file."""
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import local


class JournalReader(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name, "orders.db")
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)
        self.db.execute("CREATE TABLE events (body TEXT)")
        self.append("one")
        self.append("two")

    def append(self, event):
        self.db.execute("INSERT INTO events VALUES (?)", (json.dumps({"event_id": event}),))
        self.db.commit()

    def read(self, cursor):
        script = local.READ.replace("file:/data/orders.db", self.path.as_uri())
        output = subprocess.run([sys.executable, "-B", "-", str(cursor[0]), cursor[1]],
                                input=script.encode(), capture_output=True, check=True)
        with patch.object(local.subprocess, "run", return_value=output):
            return list(local.snapshot(cursor))

    def test_idle_append_and_replacement(self):
        rows = self.read([0, "initial"])
        self.assertEqual([event["event_id"] for _, event in rows], ["one", "two"])
        marker = rows[-1][0]
        self.assertEqual(self.read(marker), [])
        self.append("three")
        self.assertEqual([e["event_id"] for _, e in self.read(marker)], ["three"])
        self.db.execute("DELETE FROM events")
        self.append("new-one")
        self.append("new-two")
        self.assertEqual([e["event_id"] for _, e in self.read(marker)], ["new-one", "new-two"])

    def test_failed_intake_does_not_skip_event(self):
        cursor = [0, "initial"]
        events = [((i, "digest"), dict(transaction_id="order", sequence=i)) for i in (1, 2)]
        with patch.object(local, "snapshot", return_value=events), patch.object(
                local.delivery, "valid", return_value=True), patch.object(
                local.delivery, "post", side_effect=[("acked", "duplicate"), ("error", "busy")]):
            with self.assertRaises(RuntimeError):
                local.sync({"sender": "fixture"}, cursor)
        self.assertEqual(cursor, [1, "digest"])


if __name__ == "__main__":
    unittest.main()
