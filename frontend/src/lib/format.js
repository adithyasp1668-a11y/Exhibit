const pad = (n) => String(n).padStart(2, "0");

/** "14:03:12" in UTC, matching the times inside exhibits. */
export function fmtClock(iso) {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso || "";
  return `${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}:${pad(d.getUTCSeconds())}`;
}

/** "12 Dec, 14:03 UTC" */
export function fmtDateTime(iso) {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso || "";
  const month = d.toLocaleString("en-GB", { month: "short", timeZone: "UTC" });
  return `${d.getUTCDate()} ${month}, ${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())} UTC`;
}

export function timeAgo(iso, now = Date.now()) {
  const diff = Math.round((now - Date.parse(iso)) / 1000);
  if (Number.isNaN(diff)) return "";
  if (diff < -60) return `at ${fmtDateTime(iso)}`; // clock skew or future-dated sample data
  if (diff < 45) return "just now";
  const mins = Math.round(diff / 60);
  if (mins < 60) return `${mins} min ago`;
  const hrs = Math.round(mins / 60);
  if (hrs < 24) return `${hrs} h ago`;
  const days = Math.round(hrs / 24);
  return `${days} d ago`;
}

function letterFor(i) {
  let s = "";
  let n = i;
  do {
    s = String.fromCharCode(65 + (n % 26)) + s;
    n = Math.floor(n / 26) - 1;
  } while (n >= 0);
  return s;
}

/**
 * Exhibit letters ("Exhibit A") in order of first citation: ranked causes first,
 * then anything only the investigation log references.
 */
export function exhibitLetters(incident) {
  const order = [];
  const seen = new Set();
  const push = (id) => {
    if (id && !seen.has(id)) {
      seen.add(id);
      order.push(id);
    }
  };
  incident?.causes?.forEach((c) => c.claims?.forEach((cl) => cl.exhibits?.forEach(push)));
  incident?.tool_log?.forEach((t) => t.exhibits?.forEach(push));
  incident?.timeline?.forEach((t) => t.exhibits?.forEach(push));
  return new Map(order.map((id, i) => [id, letterFor(i)]));
}

export function pct(value, digits = 0) {
  return `${(value * 100).toFixed(digits)}%`;
}
