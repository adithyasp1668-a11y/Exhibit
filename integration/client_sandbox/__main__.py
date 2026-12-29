"""Run one authorized local payment exercise against the existing V2 API."""
import argparse
import json
import os
import httpx

from integration.client_sandbox.checkout import SCENARIOS, run, publish
from integration.hybrid.staging import confirm, require


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=SCENARIOS)
    parser.add_argument("--backend-port", type=int, choices=(8000, 18200), required=True)
    args = parser.parse_args()
    token = os.environ.pop("EXHIBIT_SANDBOX_EVENT_TOKEN", "")
    require(len(token) >= 32 and token.isascii() and token.isprintable(), "Set a dedicated local source credential")
    with httpx.Client(base_url=f"http://127.0.0.1:{args.backend_port}", trust_env=False, timeout=6) as client:
        # Empty payload must fail validation after authentication. No transaction is recorded.
        status = client.post("/api/v2/events", json={}, headers={"Authorization": "Bearer "+token}).status_code
        require(status == 422, "Check the local backend and source credential")
        confirm("RUN LOCAL " + args.scenario)
        result = run(args.scenario, approved=True)
        print(json.dumps(result), flush=True)
        publish(client, token, result)
        print("Events acknowledged. Check the V2 workspace for the experiment ID.")


if __name__ == "__main__":
    main()
