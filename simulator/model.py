"""A small behavioural model of Online Boutique, used to demo and evaluate Exhibit without a cluster.

Faults are injected at the cause (one service gets slow, dies, leaks memory or is
given a bad setting). Everything else is derived by propagating that through the
call graph: callers slow down and fail, traffic drops, events and logs appear.
All values are pure functions of (service, time), so repeated queries agree.
"""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

NAMESPACE = "default"
HISTORY_S = 6 * 3600  # how long the cluster has been "running"
CRASH_PERIOD_S = 75  # one crash loop: briefly up, then down
OOM_PERIOD_S = 80  # memory climbs to the limit, the container is killed, repeat


@dataclass(frozen=True)
class Service:
    port: int
    latency_ms: float  # own p95, without downstream calls
    memory_mb: float
    limit_mb: int
    cpu: float
    rps: float
    log: str  # log format: go, python, node, java, dotnet, redis
    env: Tuple[Tuple[str, str], ...] = ()


def _addr(*names: str) -> Tuple[Tuple[str, str], ...]:
    return tuple((f"{env}_ADDR", f"{svc}:{port}") for env, svc, port in (n.split("=")[0:1] + n.split("=")[1].split(":") for n in names))


SERVICES: Dict[str, Service] = {
    "frontend": Service(
        8080, 18, 52, 128, 0.11, 42, "go",
        (("PORT", "8080"),) + _addr(
            "PRODUCT_CATALOG_SERVICE=productcatalogservice:3550", "CURRENCY_SERVICE=currencyservice:7000",
            "CART_SERVICE=cartservice:7070", "RECOMMENDATION_SERVICE=recommendationservice:8080",
            "SHIPPING_SERVICE=shippingservice:50051", "CHECKOUT_SERVICE=checkoutservice:5050", "AD_SERVICE=adservice:9555",
        ),
    ),
    "checkoutservice": Service(
        5050, 22, 38, 128, 0.05, 3.1, "go",
        (("PORT", "5050"),) + _addr(
            "PRODUCT_CATALOG_SERVICE=productcatalogservice:3550", "SHIPPING_SERVICE=shippingservice:50051",
            "PAYMENT_SERVICE=paymentservice:50051", "EMAIL_SERVICE=emailservice:5000",
            "CURRENCY_SERVICE=currencyservice:7000", "CART_SERVICE=cartservice:7070",
        ),
    ),
    "productcatalogservice": Service(3550, 12, 44, 128, 0.07, 96, "go", (("PORT", "3550"), ("DISABLE_PROFILER", "1"))),
    "currencyservice": Service(7000, 8, 71, 128, 0.09, 110, "node", (("PORT", "7000"), ("DISABLE_PROFILER", "1"))),
    "cartservice": Service(7070, 10, 78, 128, 0.06, 38, "dotnet", (("REDIS_ADDR", "redis-cart:6379"),)),
    "redis-cart": Service(6379, 1.2, 24, 256, 0.02, 38, "redis"),
    "recommendationservice": Service(
        8080, 16, 148, 450, 0.08, 24, "python",
        (("PORT", "8080"),) + _addr("PRODUCT_CATALOG_SERVICE=productcatalogservice:3550"),
    ),
    "shippingservice": Service(50051, 9, 31, 128, 0.03, 12, "go", (("PORT", "50051"),)),
    "paymentservice": Service(50051, 14, 71, 128, 0.02, 3.1, "node", (("PORT", "50051"),)),
    "emailservice": Service(5000, 24, 62, 128, 0.02, 3.0, "python", (("PORT", "8080"), ("DISABLE_PROFILER", "1"))),
    "adservice": Service(9555, 15, 176, 300, 0.07, 24, "java", (("PORT", "9555"),)),
}


@dataclass(frozen=True)
class Edge:
    caller: str
    callee: str
    rpc: str
    env: str  # the caller's setting that holds the callee's address
    latency_weight: float  # how much of the callee's p95 ends up in the caller's p95
    failure_share: float  # share of the caller's requests that fail if this call fails (0 = handled gracefully)


EDGES: List[Edge] = [
    Edge("frontend", "productcatalogservice", "hipstershop.ProductCatalogService/GetProduct", "PRODUCT_CATALOG_SERVICE_ADDR", 1.0, 0.85),
    Edge("frontend", "currencyservice", "hipstershop.CurrencyService/Convert", "CURRENCY_SERVICE_ADDR", 1.0, 0.8),
    Edge("frontend", "cartservice", "hipstershop.CartService/GetCart", "CART_SERVICE_ADDR", 1.0, 0.75),
    Edge("frontend", "recommendationservice", "hipstershop.RecommendationService/ListRecommendations", "RECOMMENDATION_SERVICE_ADDR", 0.9, 0.0),
    Edge("frontend", "adservice", "hipstershop.AdService/GetAds", "AD_SERVICE_ADDR", 0.3, 0.0),
    Edge("frontend", "shippingservice", "hipstershop.ShippingService/GetQuote", "SHIPPING_SERVICE_ADDR", 0.3, 0.2),
    Edge("frontend", "checkoutservice", "hipstershop.CheckoutService/PlaceOrder", "CHECKOUT_SERVICE_ADDR", 0.25, 0.08),
    Edge("checkoutservice", "cartservice", "hipstershop.CartService/GetCart", "CART_SERVICE_ADDR", 1.0, 1.0),
    Edge("checkoutservice", "productcatalogservice", "hipstershop.ProductCatalogService/GetProduct", "PRODUCT_CATALOG_SERVICE_ADDR", 1.0, 1.0),
    Edge("checkoutservice", "currencyservice", "hipstershop.CurrencyService/Convert", "CURRENCY_SERVICE_ADDR", 1.0, 1.0),
    Edge("checkoutservice", "shippingservice", "hipstershop.ShippingService/GetQuote", "SHIPPING_SERVICE_ADDR", 1.0, 1.0),
    Edge("checkoutservice", "paymentservice", "hipstershop.PaymentService/Charge", "PAYMENT_SERVICE_ADDR", 1.0, 1.0),
    Edge("checkoutservice", "emailservice", "hipstershop.EmailService/SendOrderConfirmation", "EMAIL_SERVICE_ADDR", 1.0, 0.0),
    Edge("recommendationservice", "productcatalogservice", "hipstershop.ProductCatalogService/ListProducts", "PRODUCT_CATALOG_SERVICE_ADDR", 1.0, 1.0),
    Edge("cartservice", "redis-cart", "HGET", "REDIS_ADDR", 1.0, 1.0),
]


def calls_from(service: str) -> List[Edge]:
    return [e for e in EDGES if e.caller == service]


def noise(*key: Any) -> float:
    """A repeatable pseudo-random number in [0, 1)."""
    digest = hashlib.md5("|".join(map(str, key)).encode()).digest()
    return int.from_bytes(digest[:6], "big") / float(1 << 48)


def iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class Fault:
    kind: str  # latency | crash | oom | bad_config
    service: str
    start: float
    added_ms: float = 0.0
    env: str = ""
    value: str = ""
    end: Optional[float] = None

    def strength(self, t: float) -> float:
        """0 to 1, with a short ramp at both ends so signals do not move in one step."""
        if t < self.start:
            return 0.0
        rise = min(1.0, (t - self.start) / 30.0)
        if self.end is not None and t >= self.end:
            return rise * max(0.0, 1.0 - (t - self.end) / 30.0)
        return rise

    def active(self, t: float) -> bool:
        return t >= self.start and (self.end is None or t < self.end)


@dataclass
class Revision:
    number: int
    created: float
    env: Dict[str, str]
    image: str
    limit_mb: int


@dataclass
class Cluster:
    clock: Callable[[], float] = time.time
    faults: List[Fault] = field(default_factory=list)
    revisions: Dict[str, List[Revision]] = field(default_factory=dict)
    replicas: Dict[str, int] = field(default_factory=dict)
    down_sources: List[str] = field(default_factory=list)
    scenario: Optional[Dict[str, Any]] = None
    alert_id: Optional[str] = None  # fingerprint of the alert that the current fault raised
    booted: float = 0.0

    def __post_init__(self) -> None:
        self.reset()

    # -- state ------------------------------------------------------------

    def reset(self) -> None:
        self.booted = self.clock() - HISTORY_S
        self.faults = []
        self.scenario = None
        self.alert_id = None
        self.replicas = {s: 1 for s in SERVICES}
        self.revisions = {
            name: [Revision(1, self.booted, dict(svc.env), f"gcr.io/google-samples/microservices-demo/{name}:v0.10.7", svc.limit_mb)]
            for name, svc in SERVICES.items()
        }

    def roll_out(self, service: str, at: float, env: Optional[Dict[str, str]] = None, image: Optional[str] = None, limit_mb: Optional[int] = None) -> Revision:
        cur = self.revisions[service][-1]
        rev = Revision(cur.number + 1, at, {**cur.env, **(env or {})}, image or cur.image, limit_mb or cur.limit_mb)
        self.revisions[service].append(rev)
        return rev

    def inject(self, spec: Dict[str, Any], started_ago_s: float) -> Fault:
        """Apply a scenario's `simulate` block. Earlier faults and their history are wiped first."""
        self.reset()
        start = self.clock() - started_ago_s
        for decoy in spec.get("decoys", []):
            at = start - float(decoy["minutes_before"]) * 60
            self.roll_out(decoy["service"], at, env=decoy.get("env"), image=decoy.get("image"))
        fault = Fault(
            kind=spec["kind"], service=spec["service"], start=start, added_ms=float(spec.get("added_ms", 0)),
            env=spec.get("env", ""), value=str(spec.get("value", "")),
        )
        if fault.kind == "bad_config":
            self.roll_out(fault.service, start, env={fault.env: fault.value})
        self.faults = [fault]
        return fault

    def end_faults(self) -> None:
        now = self.clock()
        for f in self.faults:
            if f.end is None:
                f.end = now

    def _fault(self, kind: str, service: str) -> Optional[Fault]:
        """The newest one, if it happened more than once."""
        return next((f for f in reversed(self.faults) if f.kind == kind and f.service == service), None)

    # -- behaviour ----------------------------------------------------------

    def down_share(self, service: str, t: float) -> float:
        """Share of requests that find the service down (crash looping or just killed)."""
        for f in self.faults:
            if f.service == service and f.kind == "crash":
                return 0.72 * f.strength(t)
            if f.service == service and f.kind == "oom":
                return 0.34 * f.strength(t)
        return 0.0

    def wrong_address(self, edge: Edge, t: float) -> float:
        return max((f.strength(t) for f in self.faults if f.kind == "bad_config" and f.service == edge.caller and f.env == edge.env), default=0.0)

    def edge_failure(self, edge: Edge, t: float) -> float:
        return max(self.wrong_address(edge, t), self.down_share(edge.callee, t), self.error_share(edge.callee, t))

    def error_share(self, service: str, t: float) -> float:
        """Share of requests the service answers with an error."""
        ok = 1.0 - 0.002 * noise(service, "err", int(t // 30))
        for e in calls_from(service):
            ok *= 1.0 - e.failure_share * self.edge_failure(e, t)
        return 1.0 - ok

    def latency_ms(self, service: str, t: float) -> float:
        """p95 as seen by callers of the service."""
        own = SERVICES[service].latency_ms * (0.9 + 0.25 * noise(service, "lat", int(t // 30)))
        for f in self.faults:
            if f.service == service and f.kind == "latency":
                own += f.added_ms * f.strength(t) * (0.95 + 0.1 * noise(service, "slow", int(t // 30)))
            if f.service == service and f.kind == "oom":
                own += 40 * f.strength(t)  # swapping and garbage collection close to the limit
        for e in calls_from(service):
            answered = 1.0 - max(self.wrong_address(e, t), self.down_share(e.callee, t))
            own += e.latency_weight * self.latency_ms(e.callee, t) * answered
        return own

    def request_rate(self, service: str, t: float) -> float:
        svc = SERVICES[service]
        reach = 1.0 - self.down_share(service, t)
        into = [e for e in EDGES if e.callee == service]
        if into:
            # A caller with a wrong address stops sending traffic here.
            weights = {e: SERVICES[e.caller].rps for e in into}
            lost = sum(weights[e] * self.wrong_address(e, t) for e in into) / sum(weights.values())
            reach *= 1.0 - lost
        return svc.rps * reach * (0.94 + 0.12 * noise(service, "rps", int(t // 30)))

    def limit_mb(self, service: str, t: float) -> int:
        return [r for r in self.revisions[service] if r.created <= t or r.number == 1][-1].limit_mb

    def memory_mb(self, service: str, t: float) -> float:
        base = SERVICES[service].memory_mb * (0.97 + 0.06 * noise(service, "mem", int(t // 30)))
        f = self._fault("oom", service)
        if f and f.active(t):
            phase = ((t - f.start) % OOM_PERIOD_S) / OOM_PERIOD_S
            return base + (self.limit_mb(service, t) - base) * min(1.0, 0.35 + phase * 0.7)
        return base

    def cpu_cores(self, service: str, t: float) -> float:
        return SERVICES[service].cpu * (0.85 + 0.3 * noise(service, "cpu", int(t // 30)))

    def deaths(self, service: str, t: float) -> List[float]:
        """When the container died, up to t."""
        out: List[float] = []
        for f in self.faults:
            if f.service != service or f.kind not in ("crash", "oom"):
                continue
            period = CRASH_PERIOD_S if f.kind == "crash" else OOM_PERIOD_S
            at = f.start + (4 if f.kind == "crash" else period * 0.93)
            while at <= min(t, f.end or t):
                out.append(at)
                at += period
        return out

    # -- Kubernetes objects ---------------------------------------------------

    def current(self, service: str) -> Revision:
        return self.revisions[service][-1]

    def replicaset(self, service: str, rev: Revision) -> str:
        return f"{service}-{hashlib.md5(f'{service}{rev.number}'.encode()).hexdigest()[:10]}"

    def pod(self, service: str, rev: Optional[Revision] = None) -> str:
        rs = self.replicaset(service, rev or self.current(service))
        return f"{rs}-{hashlib.md5(rs.encode()).hexdigest()[10:15]}"

    def pod_at(self, service: str, t: float) -> str:
        return self.pod(service, [r for r in self.revisions[service] if r.created <= t or r.number == 1][-1])

    def cluster_ip(self, service: str) -> str:
        return f"10.96.{int(noise(service, 'ip1') * 250) + 2}.{int(noise(service, 'ip2') * 250) + 2}"

    # -- kubectl ----------------------------------------------------------------

    def kubectl(self, argv: List[str]) -> Tuple[int, str]:
        """The few write commands the action gate can send, answered the way kubectl does."""
        args = [a for a in argv[1:] if not a.startswith("--kubeconfig")]
        dry = "--dry-run=server" in args
        target = next((a.split("/", 1)[1] for a in args if a.startswith("deployment/")), "")
        if target not in SERVICES:
            return 1, f'Error from server (NotFound): deployments.apps "{target}" not found'
        suffix = " (server dry run)" if dry else ""
        value = {a.split("=", 1)[0]: a.split("=", 1)[1] for a in args if a.startswith("--") and "=" in a}
        now = self.clock()
        verb = " ".join(args[:2])

        if verb == "rollout undo":
            history = self.revisions[target]
            if "--to-revision" in value:
                wanted = [r for r in history if r.number == int(value["--to-revision"])]
                if not wanted:
                    return 1, f"error: unable to find specified revision {value['--to-revision']} in history"
                goal = wanted[0]
            elif len(history) > 1:
                goal = history[-2]
            else:
                return 1, f"error: no rollout history found for deployment \"{target}\""
            if not dry:
                history.append(Revision(history[-1].number + 1, now, dict(goal.env), goal.image, goal.limit_mb))
                f = self._fault("bad_config", target)
                bad = f is not None and goal.env.get(f.env) == f.value
                if f and f.end is None and not bad:
                    f.end = now
                elif f and f.end is not None and bad:  # a second undo goes back to the revision that failed
                    self.faults.append(replace(f, start=now, end=None))
            return 0, f"deployment.apps/{target} rolled back{suffix}"
        if args[0] == "patch" and dry:  # how a restart is dry run, see remediation.py
            return 0, f"deployment.apps/{target} patched{suffix}"
        if verb == "rollout restart":
            if dry:
                return 1, "error: unknown flag: --dry-run"
            self.roll_out(target, now)
            return 0, f"deployment.apps/{target} restarted"
        if args[0] == "scale":
            if not dry:
                self.replicas[target] = int(value["--replicas"])
            return 0, f"deployment.apps/{target} scaled{suffix}"
        if verb == "set resources":
            limit = int(value["--limits"].replace("memory=", "").replace("Mi", ""))
            if not dry:
                old = self.current(target).limit_mb
                self.roll_out(target, now, limit_mb=limit)
                f = self._fault("oom", target)
                if f and f.end is None and limit >= old * 1.5:  # enough headroom for the extra memory
                    f.end = now
            return 0, f"deployment.apps/{target} resource requirements updated{suffix}"
        return 1, f"error: unknown command {' '.join(args)!r}"
