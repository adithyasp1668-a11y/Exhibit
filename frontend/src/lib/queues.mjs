export function pendingAction(incident) {
  const action = incident.proposed_action;
  return incident.status === "confirmed" && !incident.corrected_cause &&
    Boolean(action?.command) && ["pending", "dry_run_ready"].includes(action.status);
}

export function needsDecision(incident) {
  return incident.status === "diagnosed" || pendingAction(incident);
}

export function needsAttention(incident) {
  return ["new", "investigating", "failed"].includes(incident.status) || needsDecision(incident);
}

export function matchesQueue(incident, filter) {
  if (filter === "critical") return incident.severity === "critical" && needsAttention(incident);
  if (filter === "decisions") return needsDecision(incident);
  return filter === "all" || incident.status === filter;
}

// Keep the API's chronological order within each priority group.
export function priority(incident) {
  if (!needsAttention(incident)) return 3;
  if (incident.severity === "critical") return 0;
  return incident.severity === "high" ? 1 : 2;
}
