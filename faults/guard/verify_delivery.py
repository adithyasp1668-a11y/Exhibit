"""Loopback integration test. Copies event rows only. Never changes live acknowledgements."""
import argparse
from contextlib import closing, contextmanager
import hmac
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import secrets
import sqlite3
from tempfile import TemporaryDirectory
from threading import Thread
import time

import delivery


class Sink(BaseHTTPRequestHandler):
    """Disposable test receiver for the agreed contract. No connection to Member 2."""
    def log_message(self, *args):
        pass

    def do_POST(self):
        if self.path != delivery.ROUTE:
            return self.send_error(404)
        if not hmac.compare_digest(self.headers.get("Authorization", ""), "Bearer " + self.server.token):
            return self.send_error(401)
        data = self.rfile.read(int(self.headers["Content-Length"]))
        event = json.loads(data)
        event_id = event["event_id"]
        if self.headers.get("Idempotency-Key") != event_id:
            return self.send_error(400)
        with delivery.write(self.server.path) as db:
            old = db.execute("SELECT body FROM intake WHERE event_id=?", (event_id,)).fetchone()
            if old and old[0] != data:
                return self.send_error(409)
            if not old:
                count = db.execute("SELECT count(*) FROM intake WHERE id=?",
                                   (event["transaction_id"],)).fetchone()[0]
                if event["sequence"] != count + 1:
                    return self.send_error(409)
                db.execute("INSERT INTO intake VALUES (?,?,?,?)",
                           (event_id, event["transaction_id"], event["sequence"], data))
        if self.server.lose_ack:
            # Simulate connection loss AFTER committing to SQLite.
            self.server.lose_ack = False
            self.close_connection = True
            return
        self.send_response(202)
        self.end_headers()
        self.wfile.write(json.dumps({"event_id": event_id, "duplicate": bool(old)}).encode())


@contextmanager
def local_sink(db, token, lose_ack=True):
    with delivery.write(db) as conn:
        conn.execute("""CREATE TABLE intake(event_id TEXT PRIMARY KEY, id TEXT, sequence INTEGER,
                        body BLOB, UNIQUE(id,sequence))""")
    with HTTPServer(("127.0.0.1", 0), Sink) as server:
        server.path, server.token, server.lose_ack = db, token, lose_ack
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield "http://127.0.0.1:" + str(server.server_port)
        finally:
            server.shutdown()
            thread.join()


def run(rows):
    if not rows:
        raise SystemExit("No recorded events to verify")
    with TemporaryDirectory() as folder:
        source = Path(folder) / "copy.db"
        sink = Path(folder) / "proof.db"
        token = secrets.token_urlsafe(32)
        with delivery.write(source) as db:
            db.execute("CREATE TABLE events(id TEXT, sequence INTEGER, body TEXT, PRIMARY KEY(id,sequence))")
            db.executemany("INSERT INTO events VALUES(?,?,?)", rows)
        delivery.initialize(source)
        with local_sink(sink, token) as url:
            first = json.loads(rows[0][2])
            if delivery.post(url, "invalid-local-token", first) != ("retry", "http_401"):
                raise SystemExit("Test receiver did not reject an invalid credential")
            delivery.deliver_one(source, url, token)
            if delivery.status(source, url)["results"] != {"transport": 1}:
                raise SystemExit("Expected one missing acknowledgement")
            delivery.initialize(source)  # same state after sender restart
            deadline = time.monotonic() + 12
            while time.monotonic() < deadline:
                if not delivery.deliver_one(source, url, token):
                    if delivery.status(source, url)["counts"] == {"acked": len(rows)}:
                        break
                    time.sleep(0.15)
            report = delivery.status(source, url)
            if report["counts"] != {"acked": len(rows)} or report["results"].get("duplicate") != 1:
                raise SystemExit(f"Delivery check failed: {report}")
            if delivery.post(url, token, dict(first, trace_id=secrets.token_hex(16))) != ("quarantined", "http_409"):
                raise SystemExit("Conflicting replay accepted")
            with closing(sqlite3.connect(sink)) as db:
                saved = {key: json.loads(body) for key, body in db.execute("SELECT event_id,body FROM intake")}
            if len(saved) != len(rows) or any(saved[json.loads(body)["event_id"]] != json.loads(body)
                                               for _, _, body in rows):
                raise SystemExit("Stored data differs from the journal")
            print(json.dumps({"receiver": "temporary loopback only", "orders": len({r[0] for r in rows}),
                              "unique_events": len(saved), "lost_ack_recovered": True,
                              "wrong_token": 401, "conflicting_replay": 409, "delivery": report}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--evidence", nargs="+", type=Path)
    mode.add_argument("--journal", action="store_true")
    args = parser.parse_args()
    if args.journal:
        with closing(sqlite3.connect(f"file:{delivery.DB}?mode=ro", uri=True)) as db:
            records = db.execute("SELECT id,sequence,body FROM events ORDER BY rowid").fetchall()
    else:
        records = [(e["transaction_id"], e["sequence"], json.dumps(e)) for path in args.evidence
                   for e in json.loads(path.read_text(encoding="utf-8-sig"))["events"]]
    run(records)
