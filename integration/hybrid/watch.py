"""CustomWorks catalogue monitor. Producer in WSL, optional V2 sink on the host."""
import argparse
from collections import deque
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
from uuid import uuid4

from integration.hybrid.customworks import catalogue, invoke, SHA

PROBE = """
(async () => {
  const start = performance.now()
  let code = null, valid = false
  try {
    const res = await fetch('http://127.0.0.1:4000/api/products/public',
                            {signal: AbortSignal.timeout(4000), redirect: 'error'})
    code = res.status
    const data = await res.json()
    const p = data.products?.[0]
    valid = res.status === 200 && data.products?.length === 1 && p?.id === 'cw-demo'
      && p.name === 'Exhibit test mug' && Number(p.price) === 250 && p.stock === 12
  } catch {}
  console.log(JSON.stringify([code, valid, Math.round(performance.now()-start)]))
})()
"""
NAME = "customworks-catalog-probe"


def read(compose):
    try:
        raw = invoke(*compose, "exec", "-T", "api", "node", "-e", PROBE, limit=10)
        code, valid, duration = json.loads(raw)
        if ((code is None or type(code) is int and 100 <= code <= 599)
                and type(valid) is bool and type(duration) is int and 0 <= duration <= 10000):
            return code, valid and code == 200, duration
    except (RuntimeError, ValueError, TypeError, subprocess.TimeoutExpired):
        pass
    return None, None, None


def aggregate(history, now, result):
    while history and now - history[0][0] >= 60:
        history.popleft()
    _, ok, duration = result
    point = dict(service=NAME, requests_per_second=None, error_percent=None, p95_ms=None,
                 unavailable=ok is None)
    if ok is not None:
        history.append((now, ok, duration))
        durations = sorted(row[2] for row in history)
        point.update(error_percent=100 * sum(not row[1] for row in history) / len(history),
                     p95_ms=durations[math.ceil(.95 * len(history)) - 1])
    return point


def produce(repo, count, interval):
    history = deque()
    with catalogue(repo) as (project, compose):
        i = 0
        while not count or i < count:
            start = time.monotonic()
            result = read(compose)
            point = aggregate(history, time.monotonic(), result)
            i += 1
            print(json.dumps(dict(environment=project, deployed_sha=SHA, evidence_id="obs-"+uuid4().hex,
                                  observed_at=datetime.now(timezone.utc).isoformat(), sequence=i,
                                  http_status=result[0], catalogue_ok=result[1], sample_count=len(history),
                                  observation=point)), flush=True)
            if not count or i < count:
                time.sleep(max(0, interval - (time.monotonic() - start)))


def snapshot(row):
    point = row["observation"]
    stamp = datetime.fromisoformat(row["observed_at"])
    if not -5 <= (datetime.now(timezone.utc) - stamp).total_seconds() <= 45:
        raise ValueError("Stale observation")
    if (row["deployed_sha"] != SHA or point["service"] != NAME or type(point["unavailable"]) is not bool
            or point["requests_per_second"] is not None):
        raise ValueError("Invalid source")
    for key, cap in (("error_percent", 100), ("p95_ms", 10000)):
        v = point[key]
        if not (v is None if point["unavailable"] else type(v) in (int, float) and 0 <= v <= cap):
            raise ValueError("Invalid metric")
    safe = {k: point[k] for k in ("service", "unavailable", "requests_per_second", "error_percent", "p95_ms")}
    return {"sampled_at": stamp.isoformat(), "services": [safe]}


@contextmanager
def sink(mode):
    if mode == "verify":
        from integration.hybrid.check_api import isolated_api, verify_snapshot
        with isolated_api() as api:
            yield lambda payload: all(verify_snapshot(api, payload).values())
    else:
        import httpx
        from integration.hybrid.__main__ import origin
        from integration.prometheus_connector import deliver
        token = os.environ["CUSTOMWORKS_V2_TOKEN"]
        if len(token) < 32 or not token.isascii() or not token.isprintable():
            raise ValueError("Invalid dedicated credential")
        with httpx.Client(base_url=origin(os.environ["EXHIBIT_URL"], remote=True), trust_env=False,
                          timeout=6, headers={"Authorization": "Bearer " + token}) as client:
            def upload(payload):
                deliver(client, payload)
                return True
            yield upload


def consume(mode, expected):
    count = 0
    healthy = 0
    with sink(mode) as write:
        for line in sys.stdin:
            row = json.loads(line)
            if row["sequence"] != count + 1 or not write(snapshot(row)):
                raise RuntimeError("Check source sequence or V2 readback")
            count += 1
            healthy += row["catalogue_ok"] is True
            print(json.dumps(dict(sample=count, mode=mode, stored=True, catalogue_ok=row["catalogue_ok"],
                                  observed_at=row["observed_at"], p95_ms=row["observation"]["p95_ms"])), flush=True)
    if not count or (expected and count != expected) or healthy != count:
        raise SystemExit("Check incomplete or unhealthy samples")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("probe", "verify", "publish"))
    parser.add_argument("--repo", type=Path)
    parser.add_argument("--count", type=int, default=0, help="0 runs until interrupted")
    parser.add_argument("--interval", type=int, default=5)
    args = parser.parse_args()
    if args.count < 0 or not 5 <= args.interval <= 30:
        parser.error("Use a nonnegative count and a 5 to 30 second interval")
    if args.mode == "probe":
        if not args.repo:
            parser.error("Supply --repo for the probe")
        produce(args.repo, args.count, args.interval)
    else:
        try:
            consume(args.mode, args.count)
        except Exception as error:
            raise SystemExit("V2 sink stopped: " + type(error).__name__) from None
