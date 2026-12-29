import { commitLink } from "./git-review.ts";
import type { ServiceDefinition } from "./service-map.ts";

export type SourceRef = { repository: string; revision: string; label: string };
export type Passage = { path: string; start: number; lines: string[]; url: string };
export type MappedSource = SourceRef & { passages: Passage[]; files: number };

/** Only call with a server-scanned GitHub map, never an imported JSON map or a draft. */
export function sourceRef(service: string, services: ServiceDefinition[], allowed: string[], configured?: string) {
  const matches = services.filter(s => s.repository && (s.id === service || s.label === service));
  if (matches.length !== 1) return;
  const { repository, revision, label } = matches[0];
  if (!repository || !revision || !commitLink(repository, revision) ||
      !allowed.some(r => r.toLowerCase() === repository.toLowerCase()) ||
      (configured && repository.toLowerCase() !== configured.toLowerCase())) return;
  return { repository, revision, label };
}

const safePath = (path: string) => path.length < 240 &&
  path.split("/").every(p => /^[a-z0-9_@-][a-z0-9_@.-]*$/i.test(p) &&
    !/^(?:node_modules|vendor|dist|build|test|tests|fixtures|secrets|credentials|data)$/i.test(p));
const isCode = (path: string) => safePath(path) && /\.(?:[cm]?[jt]sx?|py|go|java)$/i.test(path)
  && !/\.(?:spec|test|min)\./i.test(path);

async function read(url: string, limit: number, signal: AbortSignal) {
  const response = await fetch(url, { credentials: "omit", referrerPolicy: "no-referrer",
    redirect: "error", cache: "no-store", signal });
  if (!response.ok || !response.body || Number(response.headers.get("content-length")) > limit) return;
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let text = "", bytes = 0;
  for (;;) {
    const {done, value} = await reader.read();
    if (done) return text + decoder.decode();
    bytes += value.byteLength;
    if (bytes > limit) { await reader.cancel(); return; }
    text += decoder.decode(value, { stream: true });
  }
}

function excerpt(ref: SourceRef, path: string, code: string, terms: string[]): Passage {
  const lines = code.replace(/\r/g, "").split("\n");
  let peak = 0, best = 0;
  lines.forEach((line, i) => {
    const lower = line.toLowerCase();
    const score = terms.filter(t => lower.includes(t)).length;
    if (score > best) { best = score; peak = i; }
  });
  const index = Math.max(0, peak - 5);
  const shown = lines.slice(index, index + 16).map(line =>
    /password|credential|private.key|api.?key|token|secret|authorization|:\/\/[^/ ]+:[^/ ]+@|[a-z0-9_-]{36,}/i.test(line)
      ? "// sensitive line hidden" : line.replace(/[\u0000-\u0008\u000b-\u001f\u202a-\u202e\u2066-\u2069]/g, "").slice(0, 220));
  return { path, start: index + 1, lines: shown,
    url: "https://github.com/" + ref.repository + "/blob/" + ref.revision + "/" + path +
      "#L" + (index + 1) + "-L" + (index + shown.length) };
}

/** Public files only. No incident text, session cookie, API key or draft is sent to GitHub. */
export async function readMappedSource(ref: SourceRef, report: string): Promise<MappedSource> {
  const {repository, revision, label} = ref;
  if (!commitLink(repository, revision) || repository.trim() !== repository || !/^[a-f0-9]{40}$/.test(revision))
    throw new Error("The scan returned an invalid commit.");
  const signal = AbortSignal.timeout(16000);
  const raw = (path: string) => read("https://raw.githubusercontent.com/" + repository + "/" + revision + "/" + path,
    150000, signal).catch(() => undefined);
  const terms = [...new Set(report.toLowerCase().match(/[a-z]{4,}/g) ?? [])].slice(0, 32);
  const rank = (path: string) => terms.filter(t => path.toLowerCase().includes(t.replace(/s$/, ""))).length;
  const prefix = safePath(label) && !label.includes("/") && label !== repository.split("/")[1] ? label + "/" : "";
  const files = new Map<string, string>();
  const load = async (path: string) => {
    if (!isCode(path) || !path.startsWith(prefix)) return;
    const code = await raw(path);
    if (code?.trim() && !code.includes("\0") && !code.startsWith("version https://git-lfs")) files.set(path, code);
  };
  // Prefer the declared entry point and its local modules. Never execute a start command.
  const pkg = await raw(prefix + "package.json");
  if (pkg) {
    try {
      const data = JSON.parse(pkg);
      const main = typeof data.main === "string" ? data.main : /^node\s+([^\s]+)$/.exec(data.scripts?.start)?.[1];
      if (main) await load(prefix + main.replace(/^\.\//, ""));
    } catch { /* use the pinned tree below */ }
  }
  if (files.size) {
    const [entry, code] = [...files][0];
    const dir = entry.slice(0, entry.lastIndexOf("/") + 1);
    const local = [...code.matchAll(/(?:require\(\s*|from\s+)["']\.\/([\w./-]+)["']/g)]
      .map(m => dir + m[1] + (/\.\w+$/.test(m[1]) ? "" : entry.slice(entry.lastIndexOf("."))));
    const relevant = [...new Set(local)].filter(isCode).sort((a,b) =>
      rank(b) - rank(a) || a.length - b.length || a.localeCompare(b));
    await Promise.all(relevant.slice(0, 4).map(load));
  } else {
    const tree = await read("https://api.github.com/repos/" + repository + "/git/trees/" + revision +
      "?recursive=1", 1500000, signal).catch(() => undefined);
    if (tree) {
      const rows: { mode: string; path: string }[] = JSON.parse(tree).tree ?? [];
      const choices = rows.filter(r => /^100(644|755)$/.test(r.mode) && r.path.startsWith(prefix) && isCode(r.path));
      await Promise.all(choices.sort((a,b) => rank(b.path) - rank(a.path)).slice(0, 5).map(r => load(r.path)));
    }
  }
  if (!files.size) throw new Error("No readable public source at the scanned commit. Check the service directory, repository visibility and GitHub availability.");
  const passages = [...files].sort(([a],[b]) => rank(b) - rank(a) || a.length - b.length || a.localeCompare(b)).slice(0, 3)
    .map(([path, code]) => excerpt(ref, path, code, terms));
  return { ...ref, files: files.size, passages };
}
