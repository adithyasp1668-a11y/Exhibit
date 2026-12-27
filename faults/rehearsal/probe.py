"""A single synthetic RPC in an isolated Docker network. No live lab credentials."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from uuid import uuid4

import grpc
import httpx
import demo_pb2 as pb

ADDR = {"cartservice": 7070, "currencyservice": 7000, "paymentservice": 50051,
        "shippingservice": 50051, "emailservice": 8080, "productcatalogservice": 3550,
        "recommendationservice": 8080, "jaeger": 16686, "alerts": 9093}
OUTAGES = {"F01": "paymentservice", "F02": "shippingservice", "F03": "currencyservice"}
SLOW = {"F04": "paymentservice", "F05": "shippingservice", "F11": "paymentservice"}
WRONG = {"F06": "paymentservice", "F07": "shippingservice"}
ENV = {"CART": "cartservice", "CURRENCY": "currencyservice", "PAYMENT": "paymentservice",
       "SHIPPING": "shippingservice", "EMAIL": "emailservice", "PRODUCT_CATALOG": "productcatalogservice"}


def reachable(host, port):
    try:
        with socket.create_connection((host, port), timeout=1):
            return True
    except OSError:
        return False


def readiness():
    deadline = time.monotonic() + 25
    while True:
        states = {host: reachable(host, port) for host, port in ADDR.items()}
        if all(states.values()) or time.monotonic() > deadline:
            return states
        time.sleep(.5)


def delay_proxy(service, seconds):
    # Forward the actual gRPC payload without inspecting or logging payment data.
    # Only one method on one peer is delayed. Preserve W3C trace headers.
    rpc = "PaymentService" if service == "paymentservice" else "ShippingService"
    method = "Charge" if rpc == "PaymentService" else "ShipOrder"
    channel = grpc.insecure_channel(f"{service}:50051", options=(("grpc.enable_retries", 0),))
    server = grpc.server(ThreadPoolExecutor(max_workers=2))

    def handler(name):
        def forward(payload, context):
            metadata = [(k, v) for k, v in context.invocation_metadata() if k in ("traceparent", "tracestate")]
            if name == method:
                time.sleep(seconds)
            try:
                return channel.unary_unary(f"/hipstershop.{rpc}/{name}")(payload, metadata=metadata, timeout=5)
            except grpc.RpcError as exc:
                context.abort(exc.code(), "upstream RPC failed")
        return grpc.unary_unary_rpc_method_handler(forward)

    names = ["GetQuote", "ShipOrder"] if rpc == "ShippingService" else ["Charge"]
    server.add_generic_rpc_handlers((grpc.method_handlers_generic_handler(
        "hipstershop." + rpc, {name: handler(name) for name in names}),))
    port = server.add_insecure_port("127.0.0.1:0")
    server.start()
    return server, channel, f"127.0.0.1:{port}"


def call(addr, operation, message, response, trace):
    with grpc.insecure_channel(addr, options=(("grpc.enable_retries", 0),)) as channel:
        method = channel.unary_unary("/hipstershop." + operation,
                                     request_serializer=type(message).SerializeToString,
                                     response_deserializer=response.FromString)
        return method(message, timeout=12,
                      metadata=(("traceparent", f"00-{trace}-{secrets.token_hex(8)}-01"),))


def alert_control():
    now = datetime.now(timezone.utc)
    name = "CheckoutHighLatency"
    labels = dict(alertname=name, service="checkoutservice", severity="warning")
    body = [dict(labels=labels, startsAt=now.isoformat(), endsAt=(now+timedelta(seconds=30)).isoformat(),
                 annotations={"summary": "Check checkout latency"})]
    url = "http://alerts:9093/api/v2/alerts"
    httpx.post(url, json=body, timeout=4).raise_for_status()
    for _ in range(10):
        if any(a["labels"] == labels for a in httpx.get(url, timeout=4).raise_for_status().json()):
            return labels
        time.sleep(.3)
    raise RuntimeError("manual alert not observed")


def trace_calls(trace):
    url = "http://jaeger:16686/api/traces/" + trace
    for _ in range(26):
        response = httpx.get(url, timeout=3)
        if response.status_code == 200 and response.json().get("data"):
            data = response.json()["data"][0]
            calls = []
            for s in data["spans"]:
                if data["processes"][s["processID"]]["serviceName"] != "checkoutservice":
                    continue
                tags = {tag["key"]: tag["value"] for tag in s["tags"]}
                name = s["operationName"].split("/")[-1]
                if name not in ("GetCart","GetProduct","Convert","GetQuote","Charge","ShipOrder",
                                "PlaceOrder","EmptyCart","SendOrderConfirmation"):
                    continue
                calls.append(dict(operation=name, start_us=s["startTime"], duration_us=s["duration"],
                                  error=bool(tags.get("error")), span_id=s["spanID"]))
            if any(c["operation"] == "PlaceOrder" for c in calls):
                return sorted(calls, key=lambda c: c["start_us"])
        time.sleep(.4)
    raise RuntimeError("checkout trace unavailable")


def run(case):
    states = {host: reachable(host, port) for host, port in ADDR.items()}
    if {k for k,v in states.items() if not v} != ({OUTAGES[case]} if case in OUTAGES else set()):
        raise RuntimeError("unexpected dependency readiness: " + str(states))
    env = {k+"_SERVICE_ADDR": f"{v}:{ADDR[v]}" for k,v in ENV.items()}
    env.update(ENABLE_TRACING="1", COLLECTOR_SERVICE_ADDR="jaeger:4317",
               OTEL_SERVICE_NAME="checkoutservice", PORT="5050", GOMAXPROCS="2")
    proxy = None
    for key, service in ENV.items():
        if WRONG.get(case) == service:
            env[key+"_SERVICE_ADDR"] = "127.0.0.1:1"
        if SLOW.get(case) == service:
            proxy = delay_proxy(service, 4 if case == "F11" else 2.5)
            env[key+"_SERVICE_ADDR"] = proxy[2]
    trace, user = secrets.token_hex(16), str(uuid4())
    with tempfile.TemporaryFile() as logs:
        process = subprocess.Popen(["/checkout"], env=env, stdout=logs, stderr=logs)
        try:
            with grpc.insecure_channel("127.0.0.1:5050") as channel:
                grpc.channel_ready_future(channel).result(timeout=8)
            call("cartservice:7070", "CartService/AddItem",
                 pb.AddItemRequest(user_id=user, item=pb.CartItem(product_id="OLJCESPC7Z", quantity=1)),
                 pb.Empty, secrets.token_hex(16))
            alert = alert_control() if case == "F12" else None
            request = pb.PlaceOrderRequest(user_id=user, user_currency="USD", email="lab@example.com",
                address=pb.Address(street_address="1 Test Street", city="Mountain View", state="CA",
                                   country="United States", zip_code=94043),
                credit_card=pb.CreditCardInfo(credit_card_number="4111111111111111",
                    credit_card_expiration_month=12, credit_card_expiration_year=time.gmtime().tm_year+3,
                    credit_card_cvv=123))
            if case == "F11":
                print("READY_FOR_ROLLOUT", flush=True)
            try:
                order = call("127.0.0.1:5050", "CheckoutService/PlaceOrder", request,
                             pb.PlaceOrderResponse, trace)
                outcome = "OK" if order.order.shipping_tracking_id else "MISSING_TRACKING"
            except grpc.RpcError as exc:
                outcome = exc.code().name
            spans = trace_calls(trace)
        finally:
            process.terminate()
            process.wait(timeout=5)
            if proxy:
                proxy[0].stop(0)
                proxy[1].close()
        logs.seek(0)
        safe = []
        for line in logs:
            try:
                log = json.loads(line)
            except ValueError:
                continue
            if log.get("trace_id") != trace:
                continue
            for prefix, message in (("[PlaceOrder]", "PlaceOrder"), ("payment went through", "PaymentReceipt"),
                                    ("order confirmation email sent", "ConfirmationSent")):
                if log.get("message", "").startswith(prefix):
                    safe.append(message)
    return dict(trace_id=trace, grpc_status=outcome, logs=safe, spans=spans, readiness=states,
                endpoint_checks={k: env[k+"_SERVICE_ADDR"] == f"{v}:{ADDR[v]}" for k,v in ENV.items()},
                alert=alert)


if __name__ == "__main__":
    scenario = sys.argv[1]
    print(json.dumps(readiness() if scenario == "ready" else run(scenario)), flush=True)
