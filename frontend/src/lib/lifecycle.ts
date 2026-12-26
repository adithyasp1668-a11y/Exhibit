import type {
  ActionRecord,
  Incident,
  VerificationState,
} from "../types/contracts";

export function verificationLabels(verification?: VerificationState | null) {
  const services = {
    pending: "Service verification pending",
    healthy: "Service restored",
    failed: "Service verification failed",
    unknown: "Service outcome unknown",
  };
  const orders = {
    pending: "Transaction recovery pending",
    recovered: "Transaction recovered",
    no_impact: "No transaction impact verified",
    manual_review: "Manual intervention required",
  };
  return {
    service:
      services[verification?.service_state ?? "unknown"] ??
      "Service outcome unknown",
    transaction:
      (verification && orders[verification.transaction_state]) ||
      "Transaction outcome unknown",
  };
}

export function diagnosisLabels(
  incident?: Pick<
    Incident,
    "status" | "finding" | "review" | "evidence_version"
  >,
) {
  const finding = incident?.finding;
  const review = incident?.review;
  const currentReview =
    review?.evidence_version === incident?.evidence_version ? review : null;
  if (incident?.status === "investigating") return ["Investigating"];
  if (!finding || finding.outcome === "unavailable")
    return ["Finding unavailable"];
  if (finding.outcome === "inconclusive") return ["Investigation inconclusive"];
  if (currentReview?.decision === "reject") return ["Diagnosis rejected"];
  if (
    currentReview?.decision === "correct" ||
    (currentReview?.decision === "confirm" && finding.lead_id)
  )
    return ["Root cause identified"];
  return ["Suspected cause", "Awaiting human review"];
}

export function actionLabels(
  action?: Pick<
    ActionRecord,
    "state" | "plan_version" | "effect" | "expires_at"
  >,
  now = Date.now(),
) {
  if (!action) return ["Simulation unavailable"];
  if (action.state === "pending" || action.state === "approved") {
    const expiry = Date.parse(action.expires_at);
    if (!Number.isFinite(expiry) || !action.effect || action.plan_version < 1)
      return ["Plan unavailable"];
    if (expiry <= now) return ["Plan expired"];
    return action.state === "pending"
      ? ["Recovery simulated", "Awaiting approval"]
      : ["Plan approved"];
  }
  const states = {
    blocked: "Plan blocked",
    expired: "Plan expired",
    invalidated: "Plan invalidated",
    executing: "Recovery executing",
    verifying: "Verification in progress",
    verified: "Action verified",
    failed: "Action failed",
    unknown: "Execution outcome unknown",
  };
  return [states[action.state] ?? "Execution outcome unknown"];
}
