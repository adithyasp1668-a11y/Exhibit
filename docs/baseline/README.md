# Exhibit before redesign

Production build from 5a6e4e5, sample mode, 992 × 901 browser viewport. Next.js build passed. No console warnings or errors observed during initial navigation. These figures are illustrative. No backend, Gemini, review or infrastructure actions were tested.

| Screen | Observation | Redesign check |
|---|---|---|
| [Inbox](inbox.jpg) | Guide, metrics and filters push the first critical case near the bottom. Sample mode is easy to miss with navigation collapsed. | Keep the data source visible and surface critical work before onboarding. |
| [INC-2026-041](incident.jpg) | The map calls the catalog the root cause while awaiting review. Ranked causes start at 957 px and review at 2089 px. | Show the leading hypothesis and review state together in the first viewport. Reserve confirmed language for human decisions. |
| [Metric](metric.jpg) and [trace](trace.jpg) | MET-3 jumps below the timeline, separating evidence from the claim. Switching to TRACE-2 shows 844 ms of 892 ms in catalog. | Preserve the selected claim and scroll position while comparing exhibits. |
| [Evaluation](evaluation.jpg) | Sample warning visible. Both 83% and 92% fill their bars to the end, making comparisons across cards misleading. | Use a common 0–100% scale for percentages and retain the sample disclosure. |

Repeat at the same viewport and seed after redesign. Separately test phone and wide desktop layouts.
