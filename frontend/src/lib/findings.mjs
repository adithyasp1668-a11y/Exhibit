export function claimEvidence(cause) {
  const claims = (cause.claims ?? []).map((claim, index) => {
    const ids = [...new Set((claim.exhibits ?? []).filter(id => typeof id === "string" && id.trim()))];
    return {
      rank: cause.rank, number: index + 1, text: claim.text, ids,
      cited: claim.status === "supported" && ids.length > 0,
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
