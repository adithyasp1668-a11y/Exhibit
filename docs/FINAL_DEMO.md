# Final round demo: one failure, solved twice

**The story:** customers cannot pay because checkout was given the wrong port for the payment service. The first time, Exhibit asks an AI model. The second time it recognises the failure and reuses the proven fix, with zero AI requests.

This runs on the built-in practice shop. Say so. It is simulated telemetry, not a production cluster.

## Before you start

- Sign in needs two people: one with the roles `reviewer`, `operator` and `lab_operator` who triggers and accepts, and one with `reviewer` and `operator` who approves. The person who triggered it cannot approve it.
- `EXHIBIT_AI_MODE` must be `compact`. Memory is not used in `agent` mode.
- Do not redeploy or restart a host without a permanent disk between the two runs. The solved incidents are in the database, and a new container starts empty.
- Rehearse once with the real AI keys. Use a fresh database for the real show, or the first run is answered from memory as well.

## Run sheet

| Step | Do | Say |
| --- | --- | --- |
| 1. Trigger | Recovery, Practice, **Checkout has the wrong payment port**, Break it, open the incident | Customers cannot check out. |
| 2. Investigate | Start the investigation | It collects metrics, traces, logs, changes and cluster events, then asks one AI model once. |
| 3. Show the cause | Point at **Investigated with AI**, the number of AI requests and the cited evidence | Every claim links to a record. |
| 4. Fix | Accept the cause, try the fix on a copy, run the safety check. The second person approves | The AI never runs anything. A person approves. |
| 5. Prove it | Wait about a minute until the readings are healthy, then confirm that it is working again, with a reason | Only a proven fix is remembered. |
| 6. Again | Practice, Repair the shop, then break it with **the same fault** and investigate | The same failure comes back. |
| 7. Memory | Point at **Solved from memory, without AI**, the link to the first incident and **AI requests: 0** | Same evidence, same fix, no AI cost. |
| 8. Close | Approve and show the recovery | It still needs approval, so memory makes it faster, not reckless. |

Steps 5 and 8 each wait about a minute. Use the first wait to explain the evidence, and the second for questions. Without a confirmation, the automatic checks take five minutes to call it recovered.

## Questions to expect

**How does it know that it is the same failure?** The alert, the service and the symptom match, and the latest rollout changed the same setting from the same value to the same value. This is read from fresh evidence each time.

**What if it only looks similar?** Then the AI investigates. The same happens when a source is down, when nobody confirmed the recovery, and for good once anyone rejects, corrects or blocks an incident with this alert, or its fix does not hold.

**Which failures can it remember?** Those fixed by rolling back a recorded rollout. Crashes and slowness without such a change still go to the AI.

**Why more than one model?** `EXHIBIT_AI_ROUTES` sets a model for each type of issue: errors, latency, crashes and memory. If one fails, the other provider takes over. The current assignment is a starting point. We have not measured which model is best for which type, so do not claim that.
