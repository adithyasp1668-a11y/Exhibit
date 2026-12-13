export function mergeActivity(entries = [], event) {
  const { type, ...entry } = event;
  if (!["tool_call", "retry", "attempt", "fallback"].includes(type) ||
      !Number.isInteger(entry.step) || entries.some(row => row.step === entry.step)) return entries;
  if (type !== "tool_call") entry.kind = type;
  return [...entries, entry].sort((a, b) => a.step - b.step);
}

export function activityStats(entries = []) {
  const calls = entries.filter(row => !row.kind || row.kind === "tool");
  const attempt = entries.findLast(row => row.kind === "attempt");
  return {
    calls: calls.length,
    issues: calls.filter(row => row.status && row.status !== "ok").length,
    exhibits: new Set(calls.flatMap(row => row.exhibits ?? [])).size,
    retries: entries.filter(row => row.kind === "retry").length,
    attempt: attempt?.attempt ?? 1,
    limit: attempt?.max_attempts,
  };
}
