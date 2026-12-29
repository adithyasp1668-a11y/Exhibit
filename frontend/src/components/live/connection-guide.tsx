"use client";

import Link from "next/link";
import { useState } from "react";
import type { ApiKey } from "@/lib/live/api-keys";
import { formatUtcTimestamp } from "@/lib/format";
import type { WorkspaceConnection } from "@/lib/v2/types";
import { v2Api } from "@/lib/v2/client";
import { Problem } from "./bits";
import { useLoad } from "./provider";

const profiles = {
  observe: "Observe — read operational evidence.",
  recommend: "Recommend — propose and test changes.",
  controlled: "Controlled recovery — an operator can execute an approved change within policy.",
};

export function ConnectionGuide({ workspace, keys, connection, refreshConnection, requestedEnv, setRequestedEnv }: {
  requestedEnv: string; setRequestedEnv: (environment: string) => void;
  workspace: string; keys: ApiKey[]; connection?: WorkspaceConnection; refreshConnection: () => void;
}) {
  const [selected, setSelected] = useState("");
  const envs = useLoad(workspace, v2Api.environments);
  const choices = Array.from(new Set(["default", ...(envs.data?.items ?? []), ...(connection?.environments.map((env) => env.environment) ?? [])]));
  const environment = choices.includes(requestedEnv) ? requestedEnv : "default";
  const grants = connection?.environments.find((row) => row.environment === environment);
  const active = keys.filter((key) => key.status === "active" && (connection ?
    grants?.sources.some((s) => s.key_id === key.id) : environment === "default"));
  const credential = active.find((key) => key.id === selected) ?? active[0];
  const source = credential?.source;
  const granted = grants?.sources.find((s) => s.key_id === credential?.id && s.credential === "api_key");
  const eventsOnly = granted && !granted.may_send.includes("service_snapshots");
  const policy = useLoad(JSON.stringify([workspace, environment]), () => v2Api.policy(environment));
  const reception = useLoad(source ? JSON.stringify([workspace, source, environment]) : null, v2Api.serviceSnapshots);
  const latest = reception.data?.sources.find((row) => row.source === source && row.environment === environment);
  const [copyStatus, setCopyStatus] = useState("");
  const example = eventsOnly ? [
    "// In your workflow handler, event is the actual recorded workflow event.",
    "const response = await fetch(new URL('/api/v2/events', process.env.EXHIBIT_URL), {",
    "  method: 'POST', redirect: 'error',",
    "  headers: { Authorization: 'Bearer ' + process.env.EXHIBIT_API_KEY, 'Content-Type': 'application/json' },",
    "  body: JSON.stringify(event)",
    "});",
    "if (!response.ok) throw new Error('Event rejected: ' + response.status);",
  ].join("\n") : [
    "// Run once on your backend to check snapshot delivery.",
    "// Set EXHIBIT_URL to your Exhibit backend origin and EXHIBIT_API_KEY to the selected key.",
    "const response = await fetch(new URL('/api/v2/service-snapshots', process.env.EXHIBIT_URL), {",
    "  method: 'POST', redirect: 'error',",
    "  headers: { Authorization: 'Bearer ' + process.env.EXHIBIT_API_KEY, 'Content-Type': 'application/json' },",
    "  body: JSON.stringify({ sampled_at: new Date().toISOString(), services: [{",
    `    service: ${JSON.stringify(source)}, requests_per_second: null, error_percent: null, p95_ms: null`,
    "  }] })",
    "});",
    "if (response.status !== 202) throw new Error('Snapshot rejected: ' + response.status);",
  ].join("\n");
  return (
    <section className="stack" aria-label="Connect an application">
      <h3>Connect an application</h3>
      <p>Signed in to <strong>{workspace}</strong>. Your account determines the workspace.</p>
      <label className="field">Environment
        <select value={environment} onChange={(event) => setRequestedEnv(event.target.value)}>
          {choices.map((env) => <option key={env}>{env}</option>)}
        </select>
      </label>
      <Problem>{envs.error ?? policy.error}</Problem>
      <details><summary>Environment permissions</summary>
        <ul>{Object.entries(profiles).map(([mode, description]) =>
          <li key={mode}>{description} {mode === (grants?.profile ?? policy.data?.mode) && <strong>Current policy</strong>}</li>)}</ul>
        {policy.data && <p>Allowed services: {policy.data.services.join(", ") || "none"}. Allowed changes: {policy.data.changes.join(", ") || "none"}. Executor: {policy.data.executor_connected ? "configured" : "unavailable"}.</p>}
        <p>Your workspace administrator manages this policy. Source keys can submit metrics and business events. Trusted observation and recovery credentials are configured separately.</p>
        {grants && <ul>{grants.capabilities.map((cap) => <li key={cap.name}>
          <strong>{cap.name.replaceAll("_", " ")}</strong> · {cap.granted ? "Granted" : "Unavailable"} · {cap.detail}
          {cap.last_received_at && <> · Last received {formatUtcTimestamp(cap.last_received_at)}</>}
        </li>)}</ul>}
        <p>{!grants && "Per-capability grants are unavailable for this environment."} Check repository access on the <Link href="/services">service map</Link>.</p>
      </details>
      {!connection && environment !== "default" ? <p>This environment requires an administrator-registered source. Workspace API keys send to the default environment.</p> :
        !credential ? <p>Create a key for your application below, or ask a workspace operator to create one.</p> :
        <>
          <label className="field">Application and active credential
            <select value={credential.id} onChange={(event) => { setSelected(event.target.value); setCopyStatus(""); }}>
              {active.map((key) => <option key={key.id} value={key.id}>{key.source} · {key.hint}…</option>)}
            </select>
          </label>
          <p>Store the key in the application’s server-side environment. {eventsOnly ? "Use an actual event from the workflow registered in Exhibit." : "This example sends a new snapshot with empty measurements and replaces the previous snapshot for this source. Use a test source for a connection check."}</p>
          <details><summary>Node.js API example</summary>
            <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{example}</pre>
            <button className="control" onClick={async () => {
              try { await navigator.clipboard.writeText(example); setCopyStatus("Example copied."); }
              catch { setCopyStatus("Select the example and copy it manually."); }
            }}>Copy example</button> <span role="status">{copyStatus}</span>
          </details>
          <div><button className="control" onClick={() => { reception.reload(); refreshConnection(); }}>Verify reception</button></div>
          <Problem>{reception.error}</Problem>
          <p role="status">{granted?.last_received_at ? `Latest reception for ${source}: ${formatUtcTimestamp(granted.last_received_at)} · ${granted.status}` : latest ? `Latest snapshot for ${source} arrived ${formatUtcTimestamp(latest.received_at)} · ${latest.stale ? "stale" : "fresh"} · ${latest.services.map((s) => s.service).join(", ")}` :
            reception.data ? "No snapshot received for this application yet." : reception.error ? "" : "Checking snapshot reception…"}</p>
        </>}
      {grants && grants.services.length > 0 && <ul>{grants.services.map((s) =>
        <li key={JSON.stringify([s.source, s.service])}>{s.service} · {s.source} · {s.stale ? "Stale" : "Fresh"} · {formatUtcTimestamp(s.last_observed_at)} · {s.healthy === null ? "Health unknown" : s.healthy ? "Healthy" : "Failing"}</li>)}</ul>}
      <Link href="/activity">Inspect workspace activity</Link>
      <Link href="/sandbox">Open sandbox playground</Link>
    </section>
  );
}
