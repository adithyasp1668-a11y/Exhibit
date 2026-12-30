"""Operator-only, disposable HTTP fault exercises on 127.0.0.1."""

import secrets
import time
from contextlib import ExitStack
from threading import Event
from uuid import uuid4

import httpx

from .local_lab import server


def capture(case):
    token = secrets.token_hex(24)
    rows = []
    history = []
    started = Event()
    swapped = Event()

    def observe(source, service, query, value, op):
        rows.append(
            dict(
                id=str(uuid4()),
                source=source,
                service=service,
                query=query,
                value=value,
                operation=op,
            )
        )

    def endpoint(service):
        ready = service != {
            "F01": "paymentservice",
            "F02": "shippingservice",
            "F03": "currencyservice",
        }.get(case)

        def handle(path, h):
            if path == "/Ready":
                return (200 if ready else 503), {}
            if not ready:
                return 503, {}
            if path == "/Charge" and case in ("F04", "F11"):
                started.set()
                if case == "F11" and not swapped.wait(4):
                    return 504, {}
                time.sleep(0.25)
            if path == "/ShipOrder":
                if int(h["Weight-Grams"]) > 5000:
                    return 422, {"rejected_before_dispatch": True}
                if case == "F05":
                    time.sleep(0.25)
            return (201 if path in ("/Charge", "/ShipOrder") else 200), {}

        return handle

    with ExitStack() as stack:
        client = stack.enter_context(
            httpx.Client(
                timeout=8,
                trust_env=False,
                headers={
                    "Authorization": "Bearer " + token,
                    "Weight-Grams": "6000" if case == "F08" else "1000",
                },
            )
        )

        def bind(fn):
            return stack.enter_context(server(fn, token))

        hosts = {
            s: bind(endpoint(s))
            for s in ("shippingservice", "paymentservice", "currencyservice")
        }

        def checkout(path, h):
            for s, op in [
                ("currencyservice", "Convert"),
                ("shippingservice", "GetQuote"),
                ("paymentservice", "Charge"),
                ("shippingservice", "ShipOrder"),
            ]:
                route = "/" + op
                if (case, op) in {("F06", "Charge"), ("F07", "GetQuote")}:
                    route = "/Invalid"
                if route != "/" + op:
                    observe(
                        "configuration",
                        "checkoutservice",
                        "journal_endpoint_mismatch",
                        1,
                        op,
                    )
                    observe("log", "checkoutservice", "request_failed", 1, op)
                    return 502, {}
                start = time.perf_counter()
                resp = client.post(hosts[s] + route)
                duration = round((time.perf_counter() - start) * 1000, 3)
                history.append([op, resp.status_code])
                observe("trace", s, "request_failed", int(not resp.is_success), op)
                if resp.status_code == 503:
                    probe = client.post(hosts[s] + "/Ready")
                    observe("probe", s, "journal_ready", int(probe.is_success), op)
                if resp.json().get("rejected_before_dispatch") is True:
                    observe("log", s, "rejected_before_dispatch", 1, op)
                if not resp.is_success:
                    return 502, {}
                if op in ("Charge", "ShipOrder"):
                    observe("trace", s, "journal_completed_duration", duration, op)
            return 201, {}

        shop = bind(checkout)
        if case == "F11":
            from concurrent.futures import ThreadPoolExecutor

            old = bind(lambda p, h: (200, {"release": 1}))
            new = bind(lambda p, h: (200, {"release": 2}))
            with ThreadPoolExecutor(1) as pool:
                future = pool.submit(client.post, shop + "/PlaceOrder")
                try:
                    if not started.wait(3):
                        raise ValueError("No payment overlap")
                    versions = [
                        client.post(url + "/Version").json()["release"]
                        for url in (old, new)
                    ]
                    if versions != [1, 2]:
                        raise ValueError("Release change failed")
                    observe("release", "adservice", "release_change", 1, "Version")
                finally:
                    swapped.set()
                result = future.result()
        else:
            result = client.post(shop + "/PlaceOrder")
        observe(
            "log",
            "checkoutservice",
            "request_failed",
            int(not result.is_success),
            "PlaceOrder",
        )
    return dict(id=str(uuid4()), alerts=["checkoutservice"], rows=rows), dict(
        http=result.status_code, operations=history
    )
