# Three-minute demo and review guide

**0:00–0:35 · Start with the customer.** “The payment went through, but shipping rejected the order. Even after service recovery, who checks whether the order was completed?” Explain the separate service and business checks.

**0:35–1:20 · Show evidence.** Run the approved local exercise below. Open the printed index.html. F08 reproduces a local pre-dispatch rejection. F09 withholds traces but retains the rejection log. F12 abstains. Explicitly label the exercise as deterministic local testing. No production traffic is involved.

    & $py -m evaluation.phase11 --approve-local

**1:20–2:15 · Explain the AI result.** If available, show a previously saved Phase 9 trace and Phase 10 review privately as historical evidence. Explain how the caller error differs from the shipping rejection. Show receipt and order verification, approval requirements and the prohibition on repeating payment. No refund or retry occurs in this demonstration.

**2:15–3:00 · Present results.** Show the benchmark table. Acknowledge the ambiguous-case failure and the small sample. Explain why a fresh independent evaluation is required. End with the four-schema check.

    & $py -m evaluation.phase14

## Quota preparation

Inspect the exact project and model limits in AI Studio. Check local usage with `python -m evaluation.phase5 --status`. Tracking alone does not enforce limits. Use `python -m evaluation.phase5 --set RPM DAY` with actual positive integer allocations after accounting for other clients. The local guard reserves a quarter of the daily allocation. For a scheduled demo, `python -m evaluation.phase5 --demo-minutes 10` releases that reserve for ten minutes. Use zero to end early. This ledger is local and cannot enforce a shared project quota. If Gemini is unavailable, show a clearly labeled prior run and preserve the failure.

## Questions from judges

**Why use Gemini?** It proposes ranked alternatives from heterogeneous observations. Independent predicates check each proposal and expose the supporting or conflicting evidence.

**What if two hypotheses fit?** Abstain when the evidence cannot separate them. Show missing checks and keep the incident open.

**What prevents a second charge?** This package never calls payment or recovery systems. The execution layer must independently enforce current revision checks, approval and idempotency.

**Why use NetworkX?** It follows trace-scoped parent edges and rejects cycles. A linked error alone cannot prove the root cause.

**Did the benchmark beat the baseline?** The two primary arms tied. The current benefit demonstrated here is inspectable evidence and explicit uncertainty. More independent trials are needed to measure accuracy gains.
