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
  // Treat negative assertions conservatively until a reviewer checks the source.
  if (/\b(?:never|not|no|without|unrelated|ruled out)\b|n['’]t\b/i.test(answer)) {
    return { answer: "", cited, warning: "Negative claim withheld. Inspect the cited evidence to check what can be ruled out." };
  }
  const words = answer.replace(reference, "").toLowerCase().match(/[a-z0-9_.]+/g) ?? [];
  const weak = cited.filter(id => {
    const step = sources.get(id);
    const terms = new Set([step.summary, step.args?.service, step.args?.metric].join(" ").toLowerCase().match(/[a-z0-9_]+/g));
    return !words.some(word => word.length >= 4 && terms.has(word) && !["this","that","from","with","were","have","into"].includes(word));
  });
  const measurements = text => (text.match(/\b\d+(?:\.\d+)?\s*(?:ms\b|s\b|%|MiB\b|GiB\b)/gi) ?? [])
    .map(value => value.replace(/\s/g, "").toLowerCase());
  const recorded = new Set(measurements(cited.map(id => sources.get(id).summary).join(" ")));
  const missing = measurements(answer).filter(value => !recorded.has(value));
  if (missing.length) return { answer: "", cited, warning: "Measurements absent from cited summaries · " + [...new Set(missing)].join(", ") };
  return { answer: weak.length ? "" : answer, cited, warning: weak.length ? "No clear term match in " + weak.join(", ") + ". Inspect the source before relying on this answer." : "" };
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
