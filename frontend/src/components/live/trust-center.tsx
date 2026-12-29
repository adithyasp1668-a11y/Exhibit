"use client";

import Link from "next/link";
import { useState } from "react";
import type { WorkspaceConnection } from "@/lib/v2/types";
import { formatUtcTimestamp } from "@/lib/format";
import { CAPABILITY } from "@/lib/v2/onboarding";
import { Tag } from "./bits";

type Scope = WorkspaceConnection["environments"][number];

export function TrustCenter({ scope }: { scope: Scope }) {
  const [result, setResult] = useState("");
  const allowed = scope.capabilities.filter((item) => item.granted);
  const received = scope.capabilities.filter((item) => item.last_received_at);
  const changes = allowed.some((item) => item.name === "approved_execution");
  const quiet = scope.sources.filter((item) => item.status !== "receiving");

  async function copySummary() {
    const report = {
      profile: scope.profile,
      capabilities: scope.capabilities.map(({ name, granted, last_received_at }) => ({
        name, granted, received: Boolean(last_received_at),
      })),
      sources: scope.sources.length,
      inactiveSources: quiet.length,
    };
    try {
      await navigator.clipboard.writeText(JSON.stringify(report, null, 2));
      setResult("Summary copied without identifiers, credentials or event content.");
    } catch {
      setResult("Clipboard unavailable. Review the permissions below.");
    }
  }

  return <section className="record stack" aria-label="Trust Center">
    <div className="case-line">
      <h3>Trust Center · {scope.environment}</h3>
      <Tag tone={changes ? "act" : "quiet"}>{changes ? "Approved execution permitted" : "Execution unavailable"}</Tag>
    </div>
    <dl className="facts">
      <div><dt>Permissions granted</dt><dd>{allowed.length} of {scope.capabilities.length}</dd></div>
      <div><dt>Data categories received</dt><dd>{received.length}</dd></div>
      <div><dt>Sources quiet or unseen</dt><dd>{quiet.length} of {scope.sources.length}</dd></div>
    </dl>
    <p className="quiet-note">These are the server’s current grants and receipt history. They do not measure data retention or identify everything sent to an AI provider.</p>
    <details>
      <summary>Inspect sources and allowed data</summary>
      {scope.sources.length === 0 && <p>No registered sources.</p>}
      {scope.sources.map((source) => <div className="record" key={JSON.stringify([source.source, source.key_id])}>
        <strong>{source.source}</strong> · {source.status} · {source.credential === "api_key" ? "API key" : "Server credential"}
        <p>May send {source.may_send.join(", ") || "nothing"}</p>
        <p>Last receipt (UTC) {source.last_received_at ? formatUtcTimestamp(source.last_received_at) : "none"}</p>
      </div>)}
      <p>Received categories · {received.map((c) => CAPABILITY[c.name] ?? c.name).join(", ") || "none"}</p>
      <p>Revoke unused API keys in key management. Server credentials and execution policy require your administrator.</p>
    </details>
    <div className="case-line">
      <button type="button" className="control" onClick={copySummary}>Copy permission summary</button>
      <Link href="/activity" className="text-link">Review workspace activity</Link>
    </div>
    {result && <p role="status">{result}</p>}
  </section>;
}
