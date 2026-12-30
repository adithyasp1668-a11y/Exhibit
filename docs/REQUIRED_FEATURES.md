# Required features and their proof

Checked on 29 December 2026. "Open" means that we cannot claim it yet.

| Requirement | Where it is | Proof | Open |
|---|---|---|---|
| **1. Working, bounded investigation** | At most 12 tool calls and one evidence budget. 12 faults in [`faults/scenarios`](../faults/scenarios) | Tests, and practice faults that anyone can start | A practitioner's own words on the bottleneck. The mentor's feedback is on paper only |
| **2. Gemini in the product** | Gemini makes the diagnosis, through the Gemini API | Live site, 29 December: `gemini-3.5-flash-lite`, 15.8 seconds, `INC-20261229-01D14A` | None |
| **3. Evidence that can be checked** | Each claim opens its log, metric, trace, change or code lines. Claims without evidence are marked as unproven | `proof_linker.py`, `test_source_code.py` | None |
| **4. Human control** | Submit, follow, accept, correct, reject, approve, block. The person who wrote a fix cannot approve it | `test_code_fix.py`, and the audit trail | Automatic fixes stay **off** for this event, because every change needs an approval |
| **5. Repeatable evaluation** | [`eval/evaluate.py`](../eval/evaluate.py) gives Exhibit and a [raw-log prompt](../baseline/raw_log_prompt.py) the same faults and model. Failures count as misses | [Recorded benchmark](investigation/BENCHMARK.md) on 7 packets, misses included | **No results of the 12-scenario comparison are published.** It needs a Gemini key: see below |
| **Richer investigation** | Dry runs, confidence, history, memory without AI, four types of issue with their own model | `test_recall.py`, `test_failover.py` | Which model is best for which type is not measured |

**The baseline's limitation:** it sees only raw logs. It has no metrics, traces or changes, and cites nothing, so nobody can check its answer.

**What the recorded benchmark says:** Exhibit's checks and a plain Gemini prompt both found 5 of 5 faults. HolmesGPT, without its tools, found 3 of 5. So we claim checkable evidence and safe fixes, not better accuracy than Gemini alone.

## Publish the missing comparison

```bash
GOOGLE_API_KEY=... backend/.venv/bin/python eval/evaluate.py --runs 1 --out eval/results/
```

It stops at the daily limit and continues with `--resume`. Publish every row, including the misses.
