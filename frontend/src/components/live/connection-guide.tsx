"use client";

import Link from "next/link";
import { useState } from "react";
import type { ApiKey } from "@/lib/live/api-keys";
import { formatUtcTimestamp } from "@/lib/format";
import type { WorkspaceConnection } from "@/lib/v2/types";
import { v2Api } from "@/lib/v2/client";
import { CAPABILITY, onboardingSteps, PROFILES, serviceTone } from "@/lib/v2/onboarding";
import { Problem, Tag } from "./bits";
import "./connection-guide.css";
import { useLoad } from "./provider";
import { TrustCenter } from "./trust-center";

export function ConnectionGuide({ workspace, keys, connection, refreshConnection, requestedEnv, setRequestedEnv }: {
  requestedEnv: string; setRequestedEnv: (environment: string) => void;
  workspace: string; keys: ApiKey[]; /** Undefined while loading, null when the backend has no such route. */
  connection?: WorkspaceConnection | null; refreshConnection: () => void;
}) {
  const [selected, setSelected] = useState("");
  const envs = useLoad(workspace, v2Api.environments);
  const choices = Array.from(new Set(["default", requestedEnv, ...(envs.data?.items ?? []), ...(connection?.environments.map((env) => env.environment) ?? [])]));
  const environment = requestedEnv;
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
  const mode = grants?.profile ?? policy.data?.mode;
  const received = connection ? granted?.last_received_at : latest?.received_at;
  const services = grants?.services ?? [];
  const seen = connection ? services.filter((service) => service.source === source).length : (latest?.services.length ?? 0);
  const steps = onboardingSteps({ workspace, credential: Boolean(credential), profile: mode, received, services: seen });
  const next = steps.findIndex((step) => !step.done);
  return (
    <section className="stack connect" aria-label="Connect an application">
      <h2>Connect an application</h2>
      <ol className="connect-steps">
        {steps.map((step, index) => (
          <li key={step.label} aria-current={index === next ? "step" : undefined}>
            <Tag tone={step.done ? "good" : index === next ? "act" : "quiet"}>{step.label}</Tag>
            <span className="sr-only">{step.done ? "done" : "not done"}</span>
          </li>
        ))}
      </ol>
      <p>Workspace <strong>{workspace}</strong>. It comes from your account, so you can’t switch it here.</p>
      <label className="field"><span>Environment</span>
        <select value={environment} onChange={(event) => setRequestedEnv(event.target.value)}>
          {choices.map((env) => <option key={env}>{env}</option>)}
        </select>
      </label>
      <Problem>{envs.error ?? policy.error}</Problem>
      {grants && <TrustCenter scope={grants} key={JSON.stringify([workspace, environment])} />}

      <h3>What Exhibit may do in {environment}</h3>
      <ul className="connect-profiles">
        {PROFILES.map((profile) => (
          <li key={profile.mode} data-current={profile.mode === mode || undefined}>
            <strong>{profile.label}</strong>
            {profile.mode === mode && <Tag tone="good">Current</Tag>}
            <p>{profile.may}</p>
            <p className="quiet-note">{profile.never}</p>
          </li>
        ))}
      </ul>
      <p className="quiet-note">
        The server enforces this. Your administrator changes it in the server’s policy.
        {policy.data && ` Services it may change: ${policy.data.services.join(", ") || "none"}. Executor ${policy.data.executor_connected ? "configured" : "not configured"}.`}
      </p>
      {grants ? (
        <div className="table-scroll">
          <table>
            <caption className="sr-only">Permissions in {environment}</caption>
            <thead><tr><th>Permission</th><th>Server grants it</th><th>Last received (UTC)</th></tr></thead>
            <tbody>
              {grants.capabilities.map((cap) => (
                <tr key={cap.name}>
                  <td><strong>{CAPABILITY[cap.name] ?? cap.name.replaceAll("_", " ")}</strong><small>{cap.detail}</small></td>
                  <td><Tag tone={cap.granted ? "good" : "quiet"}>{cap.granted ? "Granted" : "Unavailable"}</Tag></td>
                  <td>{cap.last_received_at ? formatUtcTimestamp(cap.last_received_at) : "Nothing yet"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="quiet-note" role="status">{connection === undefined
          ? "Checking what the server grants…"
          : `The server has not reported individual permissions for ${environment}.`}</p>
      )}

      <h3>Send data</h3>
      {!connection && environment !== "default" ? <p>Only an administrator can register a source for this environment. Workspace keys send to the default environment.</p> :
        !credential ? <p>Create a key for your application below, or ask a workspace operator to create one.</p> :
        <>
          <label className="field"><span>Application and key</span>
            <select value={credential.id} onChange={(event) => { setSelected(event.target.value); setCopyStatus(""); }}>
              {active.map((key) => <option key={key.id} value={key.id}>{key.source} · {key.hint}…</option>)}
            </select>
          </label>
          <p>Keep the key in your application’s server-side environment. {eventsOnly ? "Send a real event from a workflow that is registered in Exhibit." : "The example sends one snapshot without measurements. It replaces the last snapshot of this source, so use a test source."}</p>
          <details className="more"><summary>Node.js API example</summary>
            <pre className="connect-code">{example}</pre>
            <div className="button-row">
              <button className="control" onClick={async () => {
                try { await navigator.clipboard.writeText(example); setCopyStatus("Copied."); }
                catch { setCopyStatus("Couldn’t copy. Select the example and copy it yourself."); }
              }}>Copy example</button>
              <span role="status">{copyStatus}</span>
            </div>
          </details>
          <Problem>{reception.error}</Problem>
          <div className="case-line">
            <button className="control" onClick={() => { reception.reload(); refreshConnection(); }}>Check for data</button>
            <span role="status">{received
              ? `Newest data from ${source}: ${formatUtcTimestamp(received)}`
              : connection !== undefined && (reception.data || connection) ? `Nothing received from ${source} yet.` : reception.error ? "" : "Checking…"}</span>
          </div>
        </>}

      {services.length > 0 && <>
        <h3>Connected services</h3>
        <div className="table-scroll">
          <table>
            <caption className="sr-only">Services seen in {environment}</caption>
            <thead><tr><th>Service</th><th>State</th><th>Last seen (UTC)</th></tr></thead>
            <tbody>
              {services.map((service) => {
                const [tone, label] = serviceTone(service);
                return <tr key={JSON.stringify([service.source, service.service])}>
                  <td><strong>{service.service}</strong><small>from {service.source}</small></td>
                  <td><Tag tone={tone}>{label}</Tag></td>
                  <td>{formatUtcTimestamp(service.last_observed_at)}</td>
                </tr>;
              })}
            </tbody>
          </table>
        </div>
      </>}
      <div className="button-row">
        <Link className="control" href="/activity">See all activity</Link>
        <Link className="control" href="/sandbox">Open the sandbox</Link>
      </div>
    </section>
  );
}
