"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { sandboxStartAvailable } from "@/lib/v2/sandbox";
import { v2Api } from "@/lib/v2/client";
import type { Experiment, SandboxCatalog } from "@/lib/v2/types";
import { formatUtcTimestamp } from "@/lib/format";
import { Panel } from "../workspace/common";
import { Problem, SignInFirst } from "./bits";
import { useAction, useLoad, useSignIn } from "./provider";

export function SandboxPlayground() {
  const { reviewer } = useSignIn();
  return reviewer ? <Playground key={reviewer.name} actor={reviewer.name} /> :
    <SignInFirst>Sign in to inspect the sandbox.</SignInFirst>;
}

function Playground({ actor }: { actor: string }) {
  const catalog = useLoad(actor, v2Api.sandbox);
  const history = useLoad(catalog.data?.enabled ? actor : null, v2Api.experiments);
  const { reload } = history;
  const { reload: refreshCatalog } = catalog;
  const refresh = () => { reload(); refreshCatalog(); };
  useEffect(() => {
    if (!catalog.data?.enabled) return;
    const timer = setInterval(() => { reload(); refreshCatalog(); }, 10_000);
    return () => clearInterval(timer);
  }, [catalog.data?.enabled, reload, refreshCatalog]);
  return <Panel title="Sandbox experiments" action={<button className="control" onClick={refresh}>Refresh sandbox</button>}>
    <div className="case-body stack">
      <Problem>{catalog.error ?? history.error}</Problem>
      {catalog.loading && <p role="status">Checking sandbox availability…</p>}
      {catalog.data && (!catalog.data.enabled ? <p>Sandbox experiments are disabled for this workspace.</p> :
        <>
          {!catalog.data.environments.length && <p>No sandbox environments are available.</p>}
          {catalog.data.environments.map((env) => <ExperimentForm key={env.environment} env={env}
            mayStart={sandboxStartAvailable(catalog.data!, env.environment, history.data?.items)}
            refresh={refresh} />)}
          <h3>Experiment history</h3>
          {history.data?.items.length === 0 && <p>No experiments have been recorded.</p>}
          {history.data?.items.map((item) => <ExperimentRecord key={item.experiment_id} item={item}
            mayStop={catalog.data!.may_start} refresh={refresh} />)}
        </>)}
    </div>
  </Panel>;
}

function ExperimentForm({ env, mayStart, refresh }: {
  env: SandboxCatalog["environments"][number]; mayStart: boolean; refresh: () => void;
}) {
  const [chosen, setChosen] = useState("");
  const scenario = env.scenarios.find((s) => s.scenario_id === chosen) ?? env.scenarios[0];
  const [duration, setDuration] = useState(Math.min(120, env.max_duration_s));
  const [reason, setReason] = useState("");
  const [authorized, setAuthorized] = useState(false);
  const { busy, error, run } = useAction();
  const eligible = env.available && mayStart && scenario?.baseline_healthy && authorized &&
    reason.trim().length > 0 && Number.isInteger(duration) && duration >= 1 && duration <= env.max_duration_s;
  return <form className="stack" onSubmit={async (e) => {
    e.preventDefault();
    if (!eligible || busy) return;
    setAuthorized(false);
    await run("start", () => v2Api.startExperiment({ environment: env.environment, scenario_id: scenario.scenario_id,
      duration_s: duration, reason: reason.trim(), authorize: true }));
    refresh();
  }}>
    <h3>{env.environment}</h3>
    <p>{env.detail}</p>
    {scenario ? <>
      <label className="field">Scenario
        <select value={scenario.scenario_id} onChange={(e) => { setChosen(e.target.value); setAuthorized(false); }}>
          {env.scenarios.map((s) => <option key={s.scenario_id} value={s.scenario_id}>{s.title}</option>)}
        </select></label>
      <p>{scenario.description}</p>
      <p>Baseline: {scenario.baseline_healthy ? "Healthy" : "Not healthy"}. {scenario.baseline_detail}</p>
      <label className="field">Duration in seconds
        <input type="number" min={1} max={env.max_duration_s} required value={duration || ""}
          onChange={(e) => { setDuration(Number(e.target.value)); setAuthorized(false); }} /></label>
      <label className="field">Reason for experiment
        <input value={reason} onChange={(e) => { setReason(e.target.value); setAuthorized(false); }} required /></label>
      <label><input type="checkbox" checked={authorized} onChange={(e) => setAuthorized(e.target.checked)} />
        I authorize this experiment in the {env.environment} sandbox.</label>
      <button className="control" disabled={!eligible || !!busy}>{busy ? "Starting…" : "Start authorized experiment"}</button>
    </> : <p>No scenarios reported.</p>}
    <Problem>{error}</Problem>
  </form>;
}

function ExperimentRecord({ item, mayStop, refresh }: { item: Experiment; mayStop: boolean; refresh: () => void }) {
  const { busy, error, run } = useAction();
  return <article className="record">
    <h3>{item.scenario_id} · {item.state.replaceAll("_", " ")}</h3>
    <p>{item.environment} · {item.experiment_id} · Authorized by {item.authorized_by}</p>
    <p>Started {formatUtcTimestamp(item.started_at)} · Ends {formatUtcTimestamp(item.ends_at)}</p>
    {item.finished_at && <p>Finished {formatUtcTimestamp(item.finished_at)}</p>}
    <p>{item.detail}</p>
    {item.incident_ids.length ? <>
      <p>Incidents observed in this environment during the experiment. Open one to inspect its investigation and recovery verification.</p>
      {item.incident_ids.map((id) => <p key={id}><Link href={`/v2-incidents?incident=${encodeURIComponent(id)}`}>{id}</Link></p>)}
    </> : <p>No incident has been linked to this experiment.</p>}
    {mayStop && item.state === "running" && <button className="control" disabled={!!busy} onClick={async () => {
      await run("stop", () => v2Api.stopExperiment(item.experiment_id)); refresh();
    }}>Stop and request cleanup</button>}
    <Problem>{error}</Problem>
  </article>;
}
