const decisions = { accept: "accepted", correct: "corrected", reject: "rejected" };
const actions = { dry_run: "Dry run", failed: "Action failed", approved: "Action approved", blocked: "Action blocked" };

export function timelineEvents(incident) {
  const rows = (incident.timeline ?? []).map(item => {
    let origin = "System";
    if (item.source === "gemini") origin = "Gemini";
    else if (item.text.endsWith(" fires on " + incident.service) && item.time === incident.firing_time) origin = "Alert";
    else if (item.text.startsWith("Diagnosed:")) origin = "Diagnosis";
    else if (item.text.startsWith("Diagnosis ")) origin = "Review";
    else if (item.text.startsWith("Action ")) origin = "Action";
    return { ...item, origin };
  });
  if (incident.firing_time && !rows.some(row => row.origin === "Alert")) {
    rows.push({ origin: "Alert", time: incident.firing_time, text: incident.alert_name + " fires on " + incident.service });
  }
  for (const review of incident.reviews ?? []) {
    const text = "Diagnosis " + (decisions[review.decision] ?? review.decision) + " by " + review.reviewer;
    const match = rows.find(row => row.origin === "Review" && row.time === review.timestamp && row.text.startsWith(text));
    if (match) match.note = review.reason;
    else rows.push({ origin: "Review", time: review.timestamp, text, note: review.reason });
  }
  // The server writes approvals and blocks twice with slightly different timestamps.
  const mirrored = rows.filter(row => row.origin === "Action");
  for (const action of incident.action_log ?? []) {
    const text = (actions[action.event] ?? action.event) + " by " + action.actor;
    const index = mirrored.findIndex(row => row.text.startsWith(text + ":") || row.text.startsWith(text + " and run:"));
    if (index >= 0) {
      const [match] = mirrored.splice(index, 1);
      if (action.event === "approved") match.note = action.note;
    } else rows.push({ origin: "Action", time: action.timestamp, text, note: action.note });
  }
  return rows.map((row, index) => {
    const ms = /(?:Z|[+-]\d{2}:\d{2})$/i.test(row.time) ? Date.parse(row.time) : NaN;
    return {
      ...row, ms, key: JSON.stringify([incident.id, row.time, row.text, index]),
      stamp: Number.isFinite(ms) ? new Date(ms).toISOString().slice(0, 19).replace("T", " ") + " UTC" : "Time unavailable",
      ids: [...new Set((row.exhibits ?? []).filter(Boolean))],
    };
  }).sort((a, b) => (Number.isFinite(a.ms) ? a.ms : Infinity) - (Number.isFinite(b.ms) ? b.ms : Infinity));
}
