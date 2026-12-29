"use client";

import Link from "next/link";
import { useState } from "react";
import { formatUtcTimestamp } from "@/lib/format";
import { sentence } from "@/lib/live/cases";
import { v2Api } from "@/lib/v2/client";
import { Heading, Panel } from "../workspace/common";
import { Problem, SignInFirst } from "./bits";
import type { V2AuditItem } from "@/lib/v2/types";
import { useSignIn, useLoad } from "./provider";

const limit = 25;

/** The server lists what it handed to an investigation. Each ID names its source. */
const evidenceIds = (entry: V2AuditItem) =>
  Array.isArray(entry.data?.evidence_ids)
    ? entry.data.evidence_ids.filter((id): id is string => typeof id === "string")
    : [];
const words = (text: string) => text.replaceAll("_", " ");

export function WorkspaceActivity() {
  const { reviewer } = useSignIn();
  return <><Heading title="Workspace activity" description="Review investigations, human decisions, execution and verification recorded by Exhibit." />
    {reviewer ? <Activity key={reviewer.name} actor={reviewer.name} /> :
      <SignInFirst>Sign in to see your workspace’s activity.</SignInFirst>}</>;
}

function Activity({ actor }: { actor: string }) {
  const [offset, setOffset] = useState(0);
  const page = useLoad(JSON.stringify([actor, offset]), () => v2Api.audit({ limit, offset }));
  return <Panel title={page.data ? `Activity in ${page.data.workspace}` : "Recorded activity"}
    action={<button className="control" onClick={page.reload}>Refresh</button>}>
    <div className="case-body">
      <Problem>{page.error}</Problem>
      {page.loading && <p role="status">Loading activity…</p>}
      {page.data && <>
        {!page.data.items.length && <p>No entries on this page.</p>}
        <ul className="records">
          {page.data.items.map((entry) => <li className="record" key={entry.id}>
            <h3>{sentence(words(entry.kind))} · {words(entry.result)}</h3>
            <p>{formatUtcTimestamp(entry.occurred_at)} · {entry.actor_type} {entry.actor} · {entry.environment}</p>
            {entry.reason && <p>{entry.reason}</p>}
            {entry.plan_id && <p className="quiet-note">Plan <code>{entry.plan_id.slice(0, 8)}</code></p>}
            {evidenceIds(entry).length > 0 && <details className="more"><summary>Evidence read ({evidenceIds(entry).length})</summary>
              <ul className="plain-list">{evidenceIds(entry).map((id) => <li key={id}><code>{id}</code></li>)}</ul></details>}
            {entry.incident_id && <Link className="text-link" href={`/v2-incidents?incident=${encodeURIComponent(entry.incident_id)}`}>Inspect incident evidence and decisions</Link>}
          </li>)}
        </ul>
      </>}
      <div className="button-row">
        <button className="control" disabled={!offset} onClick={() => setOffset(Math.max(0, offset - limit))}>Previous</button>
        <button className="control" disabled={!page.data || offset + limit >= page.data.total} onClick={() => setOffset(offset + limit)}>Next</button>
      </div>
    </div>
  </Panel>;
}
