import { supportIssue, traceOverlap } from "./evidence.mjs";
export function claimEvidence(cause, sources) {
  const claims = (cause.claims ?? []).map((claim, index) => {
    const refs = [...new Set((claim.exhibits ?? []).filter(id => typeof id === "string" && id.trim()))];
    const ids = sources ? refs.filter(id => sources.has(id)) : refs;
    const invalid = ids.length !== refs.length;
    const issue = invalid ? "A cited record is unavailable in this investigation."
      : sources && ids.length ? supportIssue(claim.text ?? "", ids, sources) : "";
    return {
      issue, overlap: sources ? traceOverlap(ids, sources) : "",
      rank: cause.rank, number: index + 1, text: claim.text, ids,
      cited: !invalid && claim.status === "supported" && ids.length > 0,
    };
  });
  const cited = claims.filter(row => row.cited);
  return {
    claims, count: cited.length,
    distinct: new Set(claims.flatMap(row => row.ids)).size,
    first: cited[0] ?? claims.find(row => row.ids.length),
  };
}

export function reviewLabel(incident) {
  if (incident.status === "rejected") return "Rejected by reviewer";
  if (incident.corrected_cause) return "Replaced by reviewer";
  if (incident.status === "confirmed") return "Accepted by reviewer";
  return "Awaiting review";
}

export function uncertainty(incident, row) {
  const gaps = [...new Set((incident.unknowns ?? []).filter(s => s?.trim()))];
  const tools = [...new Set((incident.tool_log ?? [])
    .filter(step => step.status === "unavailable" && (!step.kind || step.kind === "tool"))
    .map(step => step.tool || "Unnamed tool"))];
  const limited = tools.length > 0 || gaps.some(s => s.startsWith("Telemetry source unavailable during investigation:"));
  const check = incident.adversarial_check;
  const alternative = row.cause.rank !== 1;
  const title = alternative ? "Alternative · no separate check reported"
    : check?.status === "passed" ? "No conflict found in collected evidence"
    : check?.status === "warning" ? "Leading cause flagged for review"
    : "No check recorded for the leading cause";
  return {
    gaps, tools, limited, title, note: alternative ? null : check?.note,
    needsReview: alternative || limited || gaps.length > 0 || check?.status !== "passed"
      || row.claims.some(claim => claim.issue || claim.overlap) || !row.count || row.count < row.claims.length,
  };
}
