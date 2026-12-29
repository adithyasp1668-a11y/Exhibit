"""Read-only checks for the two physical CustomWorks incidents in V2_STAGING.md."""
import argparse
from datetime import datetime
from getpass import getpass
import os
from uuid import UUID

import httpx

from integration.hybrid.cw_executor import BASE, FIX, HEAD, SERVICE


def grounded(case):
    """Check the cited observations, even after their live freshness period ends."""
    report = case["report"]
    finding = report["findings"][0]
    ids = set(finding["supporting_ids"])
    rows = {e["evidence_id"]: e for e in case["evidence"] if e["evidence_id"] in ids}
    return (
        case["environment"] == "staging" and case["service"] == finding["service"] == SERVICE
        and case["problem"] == "request_failed" and report["incident_id"] == case["incident_id"]
        and not finding["conflicting_ids"] and len(ids) == len(rows) == 3
        and all(e["deployed_sha"] == BASE and e["service"] == SERVICE for e in rows.values())
        and any(e["source"] == "probe" and e["kind"] == "request" and e["healthy"] is False
                and (e["probe"] or {}).get("check") == "connection_refused"
                and e["probe"]["dependency"] == "catalogue-listener" for e in rows.values())
        and any(e["source"] == "probe" and e["kind"] == "deployment"
                and e["config"].get("LISTENER_PORT") == "4001" for e in rows.values())
        and any(e["source"] == "target" and e["kind"] == "deployment"
                and e["config"].get("EXPECTED_PORT") == "4000" for e in rows.values())
    )


def verified(first, solution):
    if len(first["plans"]) != 1 or not first["review"]:
        return False
    plan = first["plans"][0]
    proof = plan["verification"]
    if not proof or not plan["applied_at"]:
        return False
    reads = {
        e["evidence_id"] for e in first["evidence"]
        if e["evidence_id"] in proof["evidence_ids"] and e["deployed_sha"] == HEAD
        and e["kind"] == "request" and e["service"] == SERVICE and e["source"] == "probe" and e["healthy"] is True
        and (e["probe"] or {}).get("check") == "call_ok"
        and datetime.fromisoformat(e["observed_at"]) > datetime.fromisoformat(plan["applied_at"])
    }
    return (
        first["status"] == "closed" and first["review"]["decision"] in ("accept", "correct")
        and solution["incident_id"] == plan["incident_id"] == first["incident_id"]
        and solution["plan_id"] == plan["plan_id"] and solution["withdrawn_at"] is None
        and plan["service"] == solution["service"] == SERVICE
        and plan["environment"] == solution["environment"] == "staging"
        and plan["change"] == solution["change"] == FIX
        and plan["base_revision"] == solution["base_revision"] == BASE
        and bool(plan["approved_by"]) and plan["approved_by"] != plan["proposed_by"]
        and plan["state"] == proof["result"] == "verified" and len(reads) >= 2
        and set(solution["evidence_ids"]) == set(first["report"]["findings"][0]["supporting_ids"])
        and set(solution["verification_ids"]) == set(proof["evidence_ids"])
    )


def checks(first, solution, repeat):
    start, end = first["analysis"], repeat["analysis"]
    initial, reused = first["report"], repeat["report"]
    usage, later = initial["usage"] or {}, reused["usage"] or {}
    return {
        "Initial miss and three supporting observations": start["memory"] == "miss" and grounded(first),
        "One Gemini answer accepted on the first incident": (
            start["decision_source"] == "model" and usage.get("provider") == "google"
            and type(start["model_requests"]) is int and type(usage.get("requests")) is int
            and start["model_requests"] == usage["requests"] == 1
            and usage.get("status") == "explained" and bool(initial["model"])
            and initial["model"] == usage.get("model")
        ),
        "Approved repair, two healthy reads and stored solution": verified(first, solution),
        "New incident matched the same verified solution": (
            repeat["incident_id"] != first["incident_id"] and grounded(repeat)
            and datetime.fromisoformat(repeat["opened_at"]) > datetime.fromisoformat(solution["verified_at"])
            and set(initial["findings"][0]["supporting_ids"]).isdisjoint(reused["findings"][0]["supporting_ids"])
            and end["memory"] == "hit" and end["decision_source"] == "memory"
            and end["previous_incident_id"] == first["incident_id"]
            and end["resolution_id"] == solution["resolution_id"] and solution["times_matched"] >= 1
            and solution["withdrawn_at"] is None and reused["proposed_change"] == FIX
        ),
        "Zero repeat requests reported by both analysis and investigator": (
            type(end["model_requests"]) is int and end["model_requests"] == 0
            and type(later.get("requests")) is int and later["requests"] == 0
            and later.get("status") == "skipped_verified_recurrence" and reused["model"] is None
        ),
        "No review or plan carried over": repeat["review"] is None and repeat["plans"] == [],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first", type=UUID, required=True)
    parser.add_argument("--repeat", type=UUID, required=True)
    parser.add_argument("--resolution", type=UUID, required=True)
    parser.add_argument("--backend-port", type=int, choices=(8000, 18200, 18300), default=8000)
    args = parser.parse_args()
    code = os.environ.pop("EXHIBIT_REVIEWER_CODE", "") or getpass("Local reviewer code: ")
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{args.backend_port}/api/v2/",
                          trust_env=False, follow_redirects=False, timeout=5,
                          headers={"Authorization": "Bearer " + code}) as client:
            def read(path, field, expected):
                data = client.get(f"{path}/{expected}").raise_for_status().json()
                if data[field] != str(expected):
                    raise ValueError("Unexpected record")
                return data

            results = checks(read("incidents", "incident_id", args.first),
                             read("resolutions", "resolution_id", args.resolution),
                             read("incidents", "incident_id", args.repeat))
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError, AttributeError):
        print("Incomplete evidence. Check the local API, reviewer, IDs and investigation status.")
        return 2
    for label, passed in results.items():
        print("PASS" if passed else "FAIL", label)
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
