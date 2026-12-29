"use client";

import { useCallback, useEffect, useState } from "react";
import { Panel } from "@/components/workspace/common";
import { exhibitApi } from "@/lib/api";
import { formatUtcTimestamp } from "@/lib/format";
import { api } from "@/lib/live/client";
import { customerOutcome, metricStatus } from "@/lib/live/incident-outcome";
import type { Case } from "@/lib/live/types";
import { Problem } from "./bits";
import { hasCode } from "./code-fix";
import { useLoad, useSignIn } from "./provider";

export function IncidentOutcome({ item }: { item: Case }) {
  const { reviewer } = useSignIn();
  const key = reviewer ? `${reviewer.name}:${item.id}` : null;
  const health = useLoad(key, () => api.health(item.service));
  const recovery = useLoad(key, () => exhibitApi.incidentRecovery(item.id));
  const [now, setNow] = useState(() => Date.now());
  const refreshHealth = health.reload;
  const refreshRecovery = recovery.reload;
  const refresh = useCallback(() => {
    setNow(Date.now());
    refreshHealth();
    refreshRecovery();
  }, [refreshHealth, refreshRecovery]);
  useEffect(() => {
    if (!key) return;
    const timer = setInterval(() => {
      if (!document.hidden) refresh();
    }, 30_000);
    return () => clearInterval(timer);
  }, [key, refresh]);

  const record = recovery.data?.incident_id === item.id ? recovery.data : undefined;
  const outcome = record && customerOutcome(record);
  const metric = item.metric === "error_rate_pct" ? "error_rate" :
    item.metric === "http_request_duration_p95_ms" ? "p95_latency" : item.metric;
  const sample = health.data?.service === item.service ? health.data : undefined;
  const reading = sample && metricStatus(sample, metric, now);
  return (
    <Panel
      title="Service and customer outcomes"
      action={
        <button type="button" className="control" onClick={refresh}
          disabled={!key || health.loading || recovery.loading}>
          Refresh checks
        </button>
      }
    >
      <div className="case-body">
        <dl className="facts">
          <div>
            <dt>Service · {item.service}</dt>
            <dd>{record?.service_restored_at
              ? `Restoration recorded ${formatUtcTimestamp(record.service_restored_at)}`
              : "Restoration unconfirmed"}</dd>
          </div>
          <div>
            <dt>Customer outcome</dt>
            <dd>{outcome?.label ?? "Unknown"}</dd>
            {outcome?.recoveredAt && <small>{formatUtcTimestamp(outcome.recoveredAt)}</small>}
          </div>
          <div>
            <dt>At alert · {item.metric}</dt>
            <dd>{item.observed_value || "Unknown"}</dd>
          </div>
          <div>
            <dt>Latest check · {item.metric}</dt>
            <dd>{reading ?? (health.loading ? "Checking…" : "Unavailable")}</dd>
          </div>
          <div>
            <dt>Deployed Git revision</dt>
            <dd>{item.code_fix?.check?.running_revision?.slice(0, 7) ?? "Not reported by the service"}</dd>
          </div>
        </dl>
        {sample && <p className="quiet-note">
          {sample.source} checked {formatUtcTimestamp(sample.time)}
        </p>}
        {recovery.loading && <p role="status">Reading the recovery history…</p>}
        {health.data && !sample && <Problem>The service check belongs to a different service.</Problem>}
        {recovery.data && !record && <Problem>The recovery history belongs to a different incident.</Problem>}
        <Problem>{health.error}</Problem>
        <Problem>{recovery.error}</Problem>
        {outcome && outcome.transactions.length > 0 && (
          <details className="more">
            <summary>Affected transactions ({outcome.transactions.length})</summary>
            <ul>{outcome.transactions.map((id) => <li key={id}><code>{id}</code></li>)}</ul>
          </details>
        )}
      </div>
    </Panel>
  );
}

export function DeploymentPreview({ item, onOpenGit, source }: {
  item: Case;
  onOpenGit: () => void;
  source?: { loading: boolean; error?: string; data?: { repository: string; revision: string; files: number } };
}) {
  const proposal = item.proposed_action;
  return (
    <div className="stack">
      {proposal && (
        <>
          <p>{proposal.description}</p>
          {proposal.command && (
            <>
              <p className="quiet-note">Suggested command</p>
              <pre className="command">{proposal.command}</pre>
            </>
          )}
        </>
      )}
      {source?.data ? <p className="quiet-note">
        Read {source.data.files} source files from {source.data.repository} at <code>{source.data.revision.slice(0, 10)}</code>.
        {!hasCode(item) && " These files were fetched for review after the original investigation."}
      </p> : !hasCode(item) && <p className="quiet-note" role="status">
        {source?.loading ? "Reading source from the Service map…" : source?.error ?? "No source evidence was attached to the original investigation."}
      </p>}
      <button className="control" onClick={onOpenGit}>Review Git changes</button>
    </div>
  );
}
