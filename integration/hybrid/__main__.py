"""Run python -m integration.hybrid init, doctor or connect from the repository root."""
import argparse
from datetime import datetime, timezone
import json
import os
import re
import time

import httpx

from integration.hybrid.doctor import observation
from integration.prometheus_connector import deliver, services


def origin(value, remote=False):
    url = httpx.URL(value)
    if (url.scheme not in (("https",) if remote else ("https", "http")) or not url.host
            or url.userinfo or url.raw_path != b"/" or url.fragment):
        raise ValueError("Invalid origin")
    return url


def manifest():
    environment = os.environ["EXHIBIT_ENVIRONMENT"]
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", environment):
        raise ValueError("Invalid environment")
    return {"version": 1, "environment": environment, "services": services(os.environ["EXHIBIT_SERVICES"]),
            "source": str(origin(os.environ["PROMETHEUS_URL"])), "destination":
            str(origin(os.environ["EXHIBIT_URL"], remote=True)) if os.getenv("EXHIBIT_URL") else None}


def cycle(config, prom, dest=None):
    at = datetime.now(timezone.utc)
    rows = [observation(prom, name, at, config["environment"], config["services"])
            for name in config["services"]]
    ok = all(r["freshness"] == "fresh" for r in rows)
    if dest is not None:
        if (datetime.now(timezone.utc) - at).total_seconds() > 45:
            raise ValueError("Collection exceeded freshness window")
        points = [r.get("observation") or dict(service=r["service"], unavailable=True,
                  requests_per_second=None, error_percent=None, p95_ms=None) for r in rows]
        deliver(dest, {"sampled_at": at.isoformat(), "services": points})
    return {"ok": ok, "stored": dest is not None, "observations": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("init", "doctor", "connect"))
    parser.add_argument("--once", action="store_true", help="Stop after one delivery")
    args = parser.parse_args()
    try:
        config = manifest()
        if args.action == "init":
            print(json.dumps(config, indent=2))
            return 0
        with httpx.Client(base_url=config["source"], timeout=4, trust_env=False) as prom:
            if args.action == "doctor":
                report = cycle(config, prom)
                print(json.dumps(report, indent=2))
                return 0 if report["ok"] else 1
            token = os.environ["EXHIBIT_V2_TOKEN"]
            if not config["destination"] or len(token) < 32 or not token.isascii() or not token.isprintable():
                raise ValueError("Missing configuration")
            with httpx.Client(base_url=config["destination"], timeout=10, trust_env=False,
                              headers={"Authorization": "Bearer " + token}) as dest:
                while True:
                    started = time.monotonic()
                    report = cycle(config, prom, dest)
                    print(json.dumps({"stored": True, "ok": report["ok"]}), flush=True)
                    if args.once:
                        return 0 if report["ok"] else 1
                    time.sleep(max(5, 30 - (time.monotonic() - started)))
    except httpx.HTTPStatusError as exc:
        raise SystemExit(f"Delivery rejected (HTTP {exc.response.status_code}). Check access and configuration.") from None
    except (KeyError, ValueError, httpx.InvalidURL, httpx.HTTPError):
        raise SystemExit("Check origins, environment, service names, credential and source connectivity.") from None


if __name__ == "__main__":
    raise SystemExit(main())
