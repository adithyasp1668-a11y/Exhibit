export function evidenceSources(steps = []) {
  const sources = new Map();
  for (const step of steps) {
    if ((step.kind && step.kind !== "tool") || (step.status && step.status !== "ok")) continue;
    for (const id of step.exhibits ?? []) if (id && !sources.has(id)) sources.set(id, step);
  }
  return sources;
}

const reference = /\b(?:MET|TRACE|LOG|EVT|CHG)-\d+\b/gi;

export function checkAnswer(response, sources) {
  const answer = typeof response?.answer === "string" ? response.answer.trim() : "";
  const ids = [...new Set(Array.isArray(response?.cited_exhibits) ? response.cited_exhibits : [])];
  const cited = ids.filter(id => sources.has(id));
  const invalid = ids.length !== cited.length || (answer.match(reference) ?? []).some(id => !cited.includes(id));
  if (!answer || !cited.length || invalid) {
    return { answer: "", cited, warning: "Answer withheld. The response lacks matching citations from this investigation." };
  }
  const issue = supportIssue(answer, cited, sources);
  if (issue) return { answer: "", cited, warning: "Answer withheld. " + issue };
  return { answer, cited, warning: traceOverlap(cited, sources) };
}

export function traceOverlap(ids, sources) {
  const seen = new Set();
  for (const id of ids) {
    if (!id.startsWith("TRACE-")) continue;
    const trace = sources.get(id)?.summary?.match(/\bTrace ([\da-f]{8,}) took\b/i)?.[1]?.toLowerCase();
    if (!trace) continue;
    if (seen.has(trace)) return "Multiple exhibits report the same trace ID. Count that trace once.";
    seen.add(trace);
  }
  return "";
}

export function supportIssue(answer, cited, sources) {
  const summaries = cited.map(id => sources.get(id)?.summary || "");
  if (/\b(?:proves?|conclusively|definitely|certainly|ruled out|unrelated|guarantees?)\b/i.test(answer))
    return "The wording implies certainty. Review causality against the original records.";
  const peak = /\bpeak\s+(\d+(?:\.\d+)?)\s*(ms|s|%|cores?)\b/i;
  for (const summary of summaries) {
    const match = summary.match(peak);
    if (match && /\b(?:never|did not|didn't|failed to)\s+(?:reach(?:ed)?|hit|peak(?:ed)? at)\b/i.test(answer)

        && measurements(answer).includes((match[1]+match[2]).toLowerCase()))
      return "The denial conflicts with a recorded peak. Inspect the metric.";
  }
  // Treat negative assertions conservatively until a reviewer checks the source.
  if (/\b(?:never|not|no|without|unrelated|ruled out)\b|n['’]t\b/i.test(answer)) {
    return "Negative claim withheld. Inspect the cited evidence to check what can be ruled out.";
  }
  const words = answer.replace(reference, "").toLowerCase().match(/[a-z0-9_.]+/g) ?? [];
  const weak = cited.filter(id => {
    const step = sources.get(id);
    const terms = new Set([step.summary, step.args?.service, step.args?.metric].join(" ").toLowerCase().match(/[a-z0-9_]+/g));
    return !words.some(word => (word.length >= 4 || word === "cpu") && terms.has(word) && !["this","that","from","with","were","have","into"].includes(word));
  });
  function measurements(text) { return (text.match(/\b\d+(?:\.\d+)?\s*(?:ms\b|s\b|%|MiB\b|GiB\b|cores?\b)/gi) ?? [])
    .map(value => value.replace(/\s/g, "").toLowerCase()); }
  for (const sentence of answer.split(/(?<=[.!?])\s+|\n/)) {
    const inline = sentence.match(reference) ?? [];
    if (!inline.length) continue;
    const local = new Set(inline.flatMap(id => measurements(sources.get(id)?.summary ?? "")));
    if (measurements(sentence).some(value => !local.has(value)))
      return "A measurement is missing from the source cited in its sentence.";
  }
  const recorded = new Set(measurements(cited.map(id => sources.get(id).summary).join(" ")));
  const missing = measurements(answer).filter(value => !recorded.has(value));
  if (missing.length) return "Measurements absent from cited summaries · " + [...new Set(missing)].join(", ");
  return weak.length ? "No clear term match in " + weak.join(", ") + ". Inspect the source before relying on this statement." : "";
}

export function evidenceIssue(item, id) {
  if (!item || item.id !== id) return "The requested exhibit could not be matched.";
  const field = new Map([["metric","series"],["trace","spans"],["log","lines"],["event","events"],["change","diff"]]).get(item.type);
  if (!field) return "Unsupported exhibit type.";
  const rows = item[field];
  if (!Array.isArray(rows) || !rows.length || rows.some(r => !r || typeof r !== "object")) return "No usable records in this exhibit.";
  if (item.type === "metric" && rows.some(r => !Number.isFinite(r.value))) return "Metric values are incomplete.";
  return "";
}

export function spanPosition(span, total) {
  const { start_ms: start, duration_ms: duration } = span;
  if (![start, duration, total].every(Number.isFinite) || start < 0 || start > total || duration < 0 || total <= 0 || start + duration > total + 0.11) return null;
  return { left: start / total * 100, width: Math.min(duration, total - start) / total * 100 };
}

export function queryWindow(start, end) {
  const dates = [start, end].map(value => new Date(value));
  if (![start, end].every(value => /(?:Z|[+-]\d\d:\d\d)$/i.test(value)) ||
      dates.some(date => !Number.isFinite(date.getTime()))) return start + " → " + end;
  const [a, b] = dates.map(date => date.toISOString().slice(0, 19).replace("T", " "));
  return a + " → " + (a.slice(0, 10) === b.slice(0, 10) ? b.slice(11) : b) + " UTC";
}
