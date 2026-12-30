import type { Tone } from "../live/cases";
import type { IncidentAnalysis } from "./types";

const SOURCE: Record<IncidentAnalysis["decision_source"], string> = {
  memory: "Verified earlier fix",
  model: "AI-assisted analysis",
  rules: "Fixed rules",
  none: "No decision",
};
const MEMORY: Record<IncidentAnalysis["memory"], [Tone, string]> = {
  hit: ["good", "Match found and rechecked"],
  miss: ["quiet", "No usable match"],
  unavailable: ["bad", "Could not be checked"],
  off: ["quiet", "Not set up"],
};

/**
 * How an incident was decided. A request count the server did not report is unknown,
 * never zero. The vendor and model name are left out on purpose.
 */
export function describeDecision(analysis: IncidentAnalysis) {
  const { model_requests: requests } = analysis;
  const [memoryTone, memoryLabel] = MEMORY[analysis.memory];
  return {
    source: SOURCE[analysis.decision_source],
    aiRequests:
      requests === null ? "Not reported"
      : requests === 0 ? "0, confirmed by the server"
      : String(requests),
    /** AI was asked, but something else decided. This must not look like an AI result. */
    fellBack: analysis.decision_source !== "model" && Boolean(requests),
    fallbackReason: analysis.fallback_reason.replaceAll("_", " "),
    memoryTone,
    memoryLabel,
  };
}
