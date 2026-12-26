// Share of failed requests, in percent, during the checkout outage shown on the landing page.
//
// The outage is evaluation scenario S10. The findings are from the Gemini run saved as
// eval/results/20261212-164455/runs/S10-1-exhibit.json in commit 56bde79. These samples come
// from our simulator, regenerated for the same case. Nothing here is live data.
//
// One sample every 30 seconds from 16:38:28 to 16:48:28 UTC.
export const CHECKOUT_FAILURES = [
  0.88, 0.61, 0.35, 0.71, 0.61, 0.48, 0.57, 0.61, 0.74, 0.73, 0.61, 0.71, 0.78,
  100, 100, 100, 100, 100, 100, 100, 100,
] as const;
export const PAYMENT_FAILURES = [
  0.2, 0.14, 0.13, 0.16, 0.07, 0.02, 0.03, 0.05, 0.06, 0.09, 0.05, 0.06, 0.11,
  0.05, 0.2, 0.1, 0.13, 0.09, 0.01, 0.16, 0.14,
] as const;
