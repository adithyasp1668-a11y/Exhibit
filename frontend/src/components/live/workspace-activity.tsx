"use client";

import Link from "next/link";
import { useState } from "react";
import { formatUtcTimestamp } from "@/lib/format";
import { v2Api } from "@/lib/v2/client";
import { Heading, Panel } from "../workspace/common";
import { Problem, SignInFirst } from "./bits";
import { useSignIn, useLoad } from "./provider";

const limit = 25;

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
            <h3>{entry.kind} · {entry.result}</h3>
            <p>{formatUtcTimestamp(entry.occurred_at)} · {entry.actor_type} {entry.actor} · {entry.environment}</p>
            {entry.incident_id && <Link href={`/v2-incidents?incident=${encodeURIComponent(entry.incident_id)}`}>Inspect incident evidence and decisions</Link>}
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
