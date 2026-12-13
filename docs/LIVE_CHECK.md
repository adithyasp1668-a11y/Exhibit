# Live Gemini verification · 13 December 2026

Real Gemini requests, synthetic Online Boutique telemetry, temporary local API and SQLite database. One S01 alert was investigated twice in the same case, first normally and then after disabling Jaeger. Ground truth was productcatalogservice latency. No remediation ran. Sources were restored, the fault cleared and temporary services stopped.

The SDK's v1 API returned 404 for both latest aliases. The v1 model list included gemini-3.5-flash-lite. Both runs used this explicit model without fallbacks. The normal backend preflight passed after updating the default. Explicit environment overrides still take precedence.

| Result | Full telemetry | Jaeger offline |
|---|---|---|
| First diagnosis | productcatalogservice / latency | frontend / downstream_cascade |
| Service and type match | Yes | No |
| Confidence | 90% | 65% |
| Seconds | 14.7 | 9.2 |
| Tokens | 11,654 | 11,992 |
| Peak context tokens | 2,490 | 2,557 |
| Estimated USD | 0.005720 | 0.006068 |
| Model requests / retries | 5 / 0 | 5 / 0 |
| Stream | 10 tool calls then complete | 10 tool calls then complete |
| Leading claim references | TRACE-1, TRACE-2, MET-1, MET-2, MET-3 | MET-4, LOG-3 |

All listed references resolved through the exhibit endpoint. Copilot answered a question about the first diagnosis and cited MET-1, TRACE-1 and TRACE-2, all retrievable. This verifies reference resolution only. Costs use repository estimates for investigation calls and exclude Copilot and preflight.

The second run reported the missing graph and traces but attributed the slowdown to ad retrieval. Show the evidence gap prominently and treat the result as unconfirmed. Test alternative explanations and abstention with fresh cases in the benchmark. Both runs exceeded the proposed 10,000-token average target individually and the first took over 10 seconds. These two observations cannot establish accuracy, median latency or the effect of removing Jaeger.
See [Phase 5.3](DEVELOPMENT_STATUS.md#phase-53--exhibit-v053-copilot) for the later S01 case and three Copilot checks.
