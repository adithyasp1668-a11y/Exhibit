"""Isolated loopback checkout for engineering checks. Never imports the investigator."""

import json
import secrets
import threading
import time
from contextlib import ExitStack, contextmanager
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from uuid import uuid4

import httpx

from intelligence.models import stamp


def uid():
    return str(uuid4())


@contextmanager
def server(handle, token):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            if self.headers.get("Authorization") != "Bearer " + token:
                self.send_error(403)
                return
            status, data = handle(self.path, self.headers)
            body = json.dumps(data).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as http:
        thread = threading.Thread(
            target=http.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
        )
        thread.start()
        try:
            yield "http://127.0.0.1:" + str(http.server_port)
        finally:
            http.shutdown()
            thread.join()


def capture(directory, model, weight, *, experiment=None):
    """All state is per purchase. The service enforces its own package weight limit."""
    directory.mkdir(parents=True, exist_ok=False)
    trace = uuid4().hex
    transaction = uid()
    token = secrets.token_hex(24)
    journal = directory / "journal.jsonl"

    def record(
        service, op, parent, span, code, started, observed, event, reference=None
    ):
        entry = dict(
            event_id=uid(),
            transaction_id=transaction,
            trace_id=trace,
            span_id=span,
            parent_span_id=parent,
            service=service,
            operation=op,
            started_at=observed,
            duration_ms=round((time.perf_counter() - started) * 1000, 3),
            http_status=code,
            status="error" if code >= 400 else "ok",
            event=event,
            reference=reference,
        )
        with journal.open("a", encoding="utf8") as f:
            f.write(json.dumps(entry) + "\n")

    def service(name, handler):
        def route(path, h):
            start = time.perf_counter()
            observed = stamp()
            span = secrets.token_hex(8)
            if h["Trace"] != trace or h["Transaction"] != transaction:
                return 400, {}
            code, event, ref = handler(path, h, span)
            record(
                name, path[1:], h.get("Parent"), span, code, start, observed, event, ref
            )
            return code, {"reference": ref}

        return route

    ready = experiment != "payment-down"

    def payment(path, h, span):
        if not ready:
            return 503, "NOT_READY", None
        if experiment == "slow-payment":
            time.sleep(0.25)
        if path != "/Charge":
            return 404, "UNKNOWN", None
        return 201, "PAYMENT_SUCCEEDED", uid()

    def shipping(path, h, span):
        if path == "/GetQuote":
            return 200, "QUOTE_CREATED", None
        if path != "/ShipOrder":
            return 404, "UNKNOWN", None
        if experiment == "slow-shipping":
            time.sleep(0.25)
        if int(h["Weight-Grams"]) > 5000:
            return 422, "SHIPPING_REJECTED", None
        return 201, "SHIPPING_SUCCEEDED", uid()

    with ExitStack() as stack:
        client = stack.enter_context(
            httpx.Client(
                timeout=4,
                trust_env=False,
                headers={
                    "Authorization": "Bearer " + token,
                    "Transaction": transaction,
                    "Trace": trace,
                },
            )
        )
        pay = stack.enter_context(server(service("paymentservice", payment), token))
        ship = stack.enter_context(server(service("shippingservice", shipping), token))

        def checkout(path, h, span):
            if path != "/PlaceOrder":
                return 404, "UNKNOWN", None
            endpoint = pay + ("/Invalid" if experiment == "bad-route" else "/Charge")
            for url in [ship + "/GetQuote", endpoint, ship + "/ShipOrder"]:
                if url == endpoint and endpoint != pay + "/Charge":
                    return 502, "ENDPOINT_MISMATCH", None
                response = client.post(
                    url, headers={"Parent": span, "Weight-Grams": h["Weight-Grams"]}
                )
                if not response.is_success:
                    return 502, "CHECKOUT_FAILED", None
            return 201, "ORDER_CONFIRMED", uid()

        shop = stack.enter_context(server(service("checkoutservice", checkout), token))
        response = client.post(
            shop + "/PlaceOrder", headers={"Weight-Grams": str(weight)}
        )
        if response.status_code not in (201, 502):
            response.raise_for_status()
    entries = [json.loads(line) for line in journal.read_text().splitlines()]
    end = datetime.now(UTC)
    incident = uid()
    window = dict(window_start=stamp(end - timedelta(minutes=5)), window_end=stamp(end))
    rows = []
    for entry in entries:
        q = (
            "rejected_before_dispatch"
            if entry["event"] == "SHIPPING_REJECTED"
            else "request_failed"
        )
        rows.append(
            dict(
                evidence_id=uid(),
                incident_id=incident,
                evidence_version=1,
                source="journal",
                namespace="boutique",
                service=entry["service"],
                query=q,
                observed_at=entry["started_at"],
                received_at=stamp(),
                status="ok",
                value=int(entry["http_status"] >= 400),
                unit="bool",
                excerpt=entry["operation"] + " HTTP " + str(entry["http_status"]),
                source_ref=entry["event_id"],
                trace_id=trace,
                span_id=entry["span_id"],
                **window,
            )
        )
        if experiment is not None:

            def reading(query, value, unit):
                return dict(
                    rows[-1], evidence_id=uid(), query=query, value=value, unit=unit
                )

            if entry["service"] == "paymentservice":
                rows.append(
                    reading("journal_ready", int(entry["event"] != "NOT_READY"), "bool")
                )
            if entry["service"] == "checkoutservice":
                rows.append(
                    reading(
                        "journal_endpoint_mismatch",
                        int(entry["event"] == "ENDPOINT_MISMATCH"),
                        "bool",
                    )
                )
            if (
                entry["operation"] in ("Charge", "ShipOrder")
                and entry["http_status"] == 201
            ):
                rows.append(
                    reading("journal_completed_duration", entry["duration_ms"], "ms")
                )
    job = dict(
        incident_id=incident,
        job_id=uid(),
        environment_id="exibit-lab",
        alert_ids=[uid()],
        evidence_version=1,
        evidence_ids=[r["evidence_id"] for r in rows],
        model_id=model,
        max_calls=1,
        deadline_at=stamp(end + timedelta(seconds=45)),
        **window,
    )
    bundle = dict(
        run_id=uid(), job=job, rows=rows, alerts=["checkoutservice"], limits={}
    )
    if experiment is not None:
        bundle["limits"] = {
            s: 150
            for s in ("paymentservice", "shippingservice")
            if any(r["service"] == s for r in rows)
        }
    (directory / "bundle.json").write_text(json.dumps(bundle, indent=2))
    return bundle
