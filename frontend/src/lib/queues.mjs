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

export function matchesFilters(inc, { queue, service, severity, from, to, query }) {
  if (!matchesQueue(inc, queue) || (service && service !== inc.service) ||
      (severity && severity !== inc.severity)) return false;
  if (from || to) {
    const fired = Date.parse(inc.firing_time);
    if (!Number.isFinite(fired) || (from && fired < Date.parse(from)) ||
        (to && fired >= Date.parse(to) + 86400000)) return false;
  }
  const terms = query.trim().toLowerCase().split(/\s+/);
  const text = [inc.id, inc.alert_name, inc.service, inc.summary, inc.metric, inc.status, inc.severity,
    inc.corrected_cause?.service, inc.corrected_cause?.summary,
    ...(inc.causes ?? []).flatMap(c => [c.service, c.cause_type, c.summary]),
    ...(inc.reviews ?? []).map(r => r.reviewer), ...(inc.action_log ?? []).map(a => a.actor)
  ].join(" ").toLowerCase();
  return terms.every(term => text.includes(term));
}

export function caseHistory(inc) {
  const decisions = { accept: "Diagnosis accepted", correct: "Diagnosis corrected", reject: "Diagnosis rejected" };
  const actions = { dry_run: "Dry run", approved: "Action approved", blocked: "Action blocked", failed: "Action failed" };
  const events = [
    ...(inc.timeline ?? []).map(t => ({ time: t.time, title: t.text, note: t.exhibits?.join(", ") })),
    ...(inc.reviews ?? []).map(r => ({ time: r.timestamp, title: decisions[r.decision] ?? r.decision, actor: r.reviewer, note: r.reason })),
    ...(inc.action_log ?? []).map(a => ({ time: a.timestamp, title: actions[a.event] ?? a.event, actor: a.actor, note: a.note })),
  ];
  return events.sort((a, b) => (Date.parse(b.time) || 0) - (Date.parse(a.time) || 0));
}
