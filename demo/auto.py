"""Shows automatic fixes on the local practice shop: one incident Exhibit hands to a person, and one it fixes.

This script only breaks the shop and reports what Exhibit saved. It never investigates, approves or runs anything.
"""
import sys
import time
from datetime import datetime

import httpx

SITE = "http://127.0.0.1:3101"
BAR = "-" * 72
RECORD = {"MET": "metric", "TRACE": "request trace", "LOG": "log", "CHG": "recorded change", "EVT": "cluster event"}


def seconds(start, end):
    return max(0, round((datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds()))


def updates(case, told):
    """The lines about this case that were not told yet. `told` remembers which ones were."""
    auto = case.get("automation")
    if not auto:
        return []
    fix = case.get("proposed_action") or {}
    watch = fix.get("recovery_watch") or {}
    lines = [("start", "Exhibit started by itself and is collecting evidence")]
    if case["causes"]:
        top = case["causes"][0]
        lines.append(("cause", f"Likely cause: {top['service']}. {top['summary']} ({top['confidence']:.0%} sure)"))
        cited = sorted({exhibit for claim in top["claims"] for exhibit in claim["exhibits"]})
        named = [f"{RECORD.get(exhibit.partition('-')[0], 'record')} {exhibit}" for exhibit in cited]
        lines.append(("evidence", f"Evidence: {', '.join(named) or 'none'}"))
    for check in auto["checks"]:
        lines.append((check["label"], f"  [{'met' if check['ok'] else 'NOT MET'}] {check['label']}: {check['detail']}"))
    if fix.get("status") == "approved":
        lines.append(("ran", f"Exhibit deployed the fix: {fix['command']}"))
        took = seconds(auto["started_at"], fix["executed_at"])
        lines.append(("took", f"From start to fix: {'under a second' if took < 1 else f'{took} s'} with local rules. "
                              "An AI model takes longer. Nobody approved this."))
        lines.append(("watch", "Now it checks the service for five minutes before it calls this fixed"))
        for reading in watch.get("readings", []):
            state = "healthy" if reading["below_limit"] else "not healthy yet"
            lines.append((reading["checked_at"], f"  {watch['service']} {watch['metric'].replace('_', ' ')}: "
                                                 f"{reading['value']:g}{watch['unit']} ({state})"))
    if auto["status"] == "handed_over":
        lines.append(("end", f"HANDED TO A PERSON: {auto['reason']}"))
    elif auto["status"] == "fixed":
        lines.append(("end", f"FIXED: {auto['reason']}"))
    fresh = [line for key, line in lines if key not in told]
    told.update(key for key, _ in lines)
    return fresh


def follow(api, incident, limit_s, say=print, sleep=time.sleep):
    """Report on an incident until Exhibit is done with it. Returns how it ended."""
    told = set()
    for _ in range(limit_s):
        case = api.get(f"incidents/{incident}").raise_for_status().json()
        for line in updates(case, told):
            say(f"{datetime.now():%H:%M:%S}  {line}")
        if "end" in told:
            return case["automation"]["status"]
        sleep(1)
    raise RuntimeError(f"Exhibit did not finish {incident} in time")


def pause(text):
    if sys.stdin.isatty():
        input(f"\n{text} Press Enter. ")


def act(api, sim, title, scenario, expected, limit_s):
    print(f"\n{BAR}\n{title}\n{BAR}")
    sent = sim.post("/sim/inject", json={"scenario_id": scenario, "notify": True}).raise_for_status().json()
    incident = sent["incidents"][0]
    print(f"Alert sent: {sent['alert']['annotations']['summary']}\nWatch it at {SITE}/incidents/{incident}\n", flush=True)
    found = follow(api, incident, limit_s, say=lambda line: print(line, flush=True))
    if found != expected:
        raise RuntimeError(f"Expected {incident} to end as {expected}, but it is {found}")


def main():
    # The simulator keeps the browser and this script on the same practice shop.
    with httpx.Client(base_url="http://127.0.0.1:18001/api/", timeout=10) as api, \
            httpx.Client(base_url="http://127.0.0.1:19900", timeout=15) as sim:
        if not api.get("config").raise_for_status().json().get("offline_demo") or api.get("incidents").raise_for_status().json():
            raise RuntimeError("Expected an empty offline session")
        print(f"\nAUTOMATIC FIXES, on a simulated shop with local rules instead of an AI model\n\n"
              f"Open {SITE}/incidents to follow along.\nTo use the stop switch in Settings, sign in as Asha Demo with demo-reviewer-0001.")
        pause("Ready to break the shop?")
        act(api, sim, "1 of 2  A slow page. The cause is likely, but there is no safe fix.", "S01", "handed_over", 60)
        pause("Next: a failure with a clear cause.")
        act(api, sim, "2 of 2  Checkout is broken by a bad setting. The cause and the fix are clear.", "S10", "fixed", 400)
    print(f"\n{BAR}\nDone. One incident fixed without a person, one handed to a person.\n"
          f"Both, with every limit and its evidence, are at {SITE}/incidents\nPress Ctrl+C to stop.\n{BAR}", flush=True)


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        print()
    except (RuntimeError, httpx.HTTPError) as problem:
        sys.exit(f"The demo story stopped: {problem}")
