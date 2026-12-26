# Development evaluation · Member 3

The operator recorded these results on Windows using gemini-3.5-flash-lite. Seven local checkout packets contained five faults, a healthy control and an ambiguous control. The primary arms each allowed one model generation per packet with the same normalized input. A fault check requires the correct lead with supporting citations. A control requires valid abstention. Invalid outputs count as misses.

| Method | Top 1 faults | Supported hits | All checks | Errors | Engine median | Reported tokens |
|---|---:|---:|---:|---:|---:|---:|
| Single-prompt Gemini | 5/5 | 5/5 | 6/7 | 1 | 2,032 ms | 8,445 |
| Gemini with Fault DNA | 5/5 | 5/5 | 6/7 | 1 | 2,264 ms | 8,474 |
| HolmesGPT SDK 0.50.0 | 3/5 | 3/5 | 5/7 | 0 | Separate timing | Unreported |

Both primary arms returned invalid output for the ambiguous control. Both abstained on the healthy case. The later evidence screen classified the ambiguous packet as symptoms only. The original miss remains in the table. Fault DNA took 232 ms longer at the median and used 29 more reported tokens. This sample shows no accuracy advantage over Gemini alone.

HolmesGPT used a different system prompt, JSON parser and a single tool-free turn on the same frozen packets. Its elapsed times include container startup. It passed both controls and missed both latency cases. This does not evaluate its live tool use.

## Separate engineering checks

- All 12 local predicate checks passed. Two were evidence removals, one used a local version-change proxy and one was a healthy control. These checks made zero model calls.
- Seven journal reviews yielded one incomplete checkout, three confirmed orders, two without observed receipts and one manual review. No recovery was executed. No financial exposure was measured.
- All seven saved findings passed local handoff validation. Five translated to provisional, one to inconclusive and one to unavailable. This validates a local interface only.

## Before claiming integrated results

Use fresh independent cases with externally retained prediction digests. Freeze the window and coverage before diagnosis. Separate controls, ablations, invalid injections and real faults. Repeat trials and retain failures. Measure wall time to a correct supported diagnosis, top-1 and top-3, unsupported claims, provider errors, token usage and human steps. Compare like-for-like access and budgets. Track service verification and order recovery separately. Report verified outcomes, unresolved amount by currency, duplicate charges and unauthorized writes only when independently measured.
