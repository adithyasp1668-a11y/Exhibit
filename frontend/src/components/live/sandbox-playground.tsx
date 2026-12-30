"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { EXPERIMENT_STATE, MIN_DURATION_S, sandboxBlock, sandboxStartAvailable, validDuration, validExperimentReason } from "@/lib/v2/sandbox";
import { INVESTIGATION_LABEL, PLAN_STATE_LABEL, SERVICE_STATE_LABEL } from "@/lib/v2/helpers";
import { v2Api } from "@/lib/v2/client";
import type { Experiment, SandboxCatalog } from "@/lib/v2/types";
import { ApiError } from "@/lib/live/client";
import { formatUtcTimestamp } from "@/lib/format";
import { Panel } from "../workspace/common";
import { Problem, SignInFirst, Tag } from "./bits";
import { useAction, useLoad, useSignIn } from "./provider";

const REFRESH_MS = 10_000;
/** Older incidents stay one click away, so a long history does not load them all. */
const LIVE_RECORDS = 3;

export function SandboxPlayground() {
  const { reviewer } = useSignIn();
  return reviewer ? <Playground key={reviewer.name} actor={reviewer.name} mayStop={reviewer.roles.includes("operator")} /> :
    <SignInFirst>Sign in to inspect the sandbox.</SignInFirst>;
}

function Playground({ actor, mayStop }: { actor: string; mayStop: boolean }) {
  const catalog = useLoad(actor, async () => {
    try { return await v2Api.sandbox(); }
    catch (error) {
      if (error instanceof ApiError && error.status === 404)
        throw new Error("This backend has no sandbox yet. Ask your administrator to update it.");
      throw error;
    }
  });
  const shown = catalog.data ?? catalog.last;
  const history = useLoad(shown?.enabled ? actor : null, v2Api.experiments);
  const items = (history.data ?? history.last)?.items;
  const { reload } = history;
  const { reload: refreshCatalog } = catalog;
  const refresh = () => { reload(); refreshCatalog(); };
  useEffect(() => {
    if (!shown?.enabled) return;
    const timer = setInterval(() => { reload(); refreshCatalog(); }, REFRESH_MS);
    return () => clearInterval(timer);
  }, [shown?.enabled, reload, refreshCatalog]);
  return <Panel title="Sandbox experiments" action={<button className="control" onClick={refresh}>Refresh</button>}>
    <div className="case-body stack">
      <p className="quiet-note">Test application only. Each experiment causes a real, temporary fault there. Nothing here reaches production.</p>
      <Problem>{catalog.error ?? history.error}</Problem>
      {!shown && !catalog.error && <p role="status">Checking sandbox availability…</p>}
      {shown && (!shown.enabled ? <p>Sandbox experiments are switched off for this workspace.</p> :
        <>
          {!shown.environments.length && <p>No sandbox environments are registered.</p>}
          {shown.environments.map((env) => <ExperimentForm key={env.environment} env={env}
            // After a failed refresh the last reading is shown, but it cannot start anything.
            blocked={catalog.data && !history.error ? sandboxBlock(shown, env, items) : "Waiting for a fresh answer from the server."}
            mayStart={Boolean(catalog.data && !history.error) && sandboxStartAvailable(shown, env.environment, items)}
            refresh={refresh} />)}
          <h2>Experiment history</h2>
          {items?.length === 0 && <p>No experiments have been recorded.</p>}
          {items?.map((item, index) => <ExperimentRecord key={item.experiment_id} item={item} live={index < LIVE_RECORDS}
            mayStop={mayStop} refresh={refresh} />)}
        </>)}
    </div>
  </Panel>;
}

function ExperimentForm({ env, mayStart, blocked, refresh }: {
  env: SandboxCatalog["environments"][number]; mayStart: boolean; blocked: string | null; refresh: () => void;
}) {
  const [chosen, setChosen] = useState("");
  const scenario = env.scenarios.find((s) => s.scenario_id === chosen) ?? env.scenarios[0];
  const [duration, setDuration] = useState(Math.min(120, env.max_duration_s));
  const [reason, setReason] = useState("");
  const [authorizedScenario, setAuthorizedScenario] = useState<string>();
  const [reconcile, setReconcile] = useState(false);
  const checkout = env.environment === "staging" && ["ORDER_CONFIRMATION_FAILURE", "DUPLICATE_CHECKOUT", "DEPENDENCY_TIMEOUT"].includes(scenario?.scenario_id ?? "");
  const authorized = !!scenario && authorizedScenario === scenario.scenario_id;
  const { busy, error, run } = useAction();
  const eligible = env.available && mayStart && scenario?.baseline_healthy && authorized &&
    validExperimentReason(reason) && validDuration(duration, env.max_duration_s);
  return <form className="stack" onSubmit={async (e) => {
    e.preventDefault();
    if (!eligible || busy) return;
    setAuthorizedScenario(undefined);
    await run("start", () => v2Api.startExperiment({ environment: env.environment, scenario_id: scenario.scenario_id,
      duration_s: duration, reason: reason.trim(), authorize: true,
      ...(checkout && reconcile ? { reconcile_checkout: true } : {}) }));
    setReconcile(false);
    refresh();
  }}>
    <h2>{env.environment}</h2>
    {env.detail && <p>{env.detail}</p>}
    {scenario ? <>
      <label className="field"><span>Scenario</span>
        <select value={scenario.scenario_id} onChange={(e) => { setChosen(e.target.value); setReconcile(false); setAuthorizedScenario(undefined); }}>
          {env.scenarios.map((s) => <option key={s.scenario_id} value={s.scenario_id}>{s.title}</option>)}
        </select></label>
      <p>{scenario.description}</p>
      <div className="case-line">
        <Tag tone={scenario.baseline_healthy ? "good" : "bad"}>{scenario.baseline_healthy ? "Healthy before the test" : "Not healthy"}</Tag>
        <span className="quiet-note">{scenario.baseline_detail}</span>
      </div>
      <label className="field"><span>Duration in seconds ({MIN_DURATION_S} to {env.max_duration_s})</span>
        <input type="number" min={MIN_DURATION_S} max={env.max_duration_s} required value={duration || ""}
          onChange={(e) => { setDuration(Number(e.target.value)); setAuthorizedScenario(undefined); }} /></label>
      <label className="field"><span>Reason for the experiment (5 to 400 characters)</span>
        <input value={reason} onChange={(e) => { setReason(e.target.value); setAuthorizedScenario(undefined); }} required /></label>
      {checkout && <label><input type="checkbox" checked={reconcile} onChange={(e) => {
        setReconcile(e.target.checked); setAuthorizedScenario(undefined);
      }} />{" "}I also authorize checking the temporary payment receipt and completing one missing test order.
        No payment retry. The original incident remains available for review.</label>}
      <label><input type="checkbox" checked={authorized} onChange={(e) => setAuthorizedScenario(e.target.checked ? scenario.scenario_id : undefined)} />{" "}
        I authorize this experiment in the {env.environment} sandbox.</label>
      {(blocked || !scenario.baseline_healthy) && <p className="quiet-note" role="status">
        {blocked ?? "The application must be healthy before an experiment can start."}</p>}
      <div><button className="control strong" disabled={!eligible || !!busy}>{busy ? "Starting…" : "Start authorized experiment"}</button></div>
    </> : <p>No scenarios reported.</p>}
    <Problem>{error}</Problem>
  </form>;
}

/** What Exhibit observed. The incident says whether anything recovered, not the experiment. */
function ObservedIncident({ id, live }: { id: string; live: boolean }) {
  const { data, last, error, reload } = useLoad(live ? id : null, () => v2Api.incident(id));
  useEffect(() => {
    if (!live) return;
    const timer = setInterval(reload, REFRESH_MS);
    return () => clearInterval(timer);
  }, [live, reload]);
  const incident = data ?? last;
  const plan = incident?.plans[0];
  return <div>
    <Link className="text-link" href={`/v2-incidents?incident=${encodeURIComponent(id)}`}>{incident?.title ?? `Incident ${id.slice(0, 8)}`}</Link>
    {incident && <dl className="facts">
      <div><dt>Investigation</dt><dd><Tag tone={INVESTIGATION_LABEL[incident.investigation.status][0]}>{INVESTIGATION_LABEL[incident.investigation.status][1]}</Tag></dd></div>
      <div><dt>Newest fix</dt><dd>{plan ? <Tag tone={PLAN_STATE_LABEL[plan.state][0]}>{PLAN_STATE_LABEL[plan.state][1]}</Tag> : "None proposed"}</dd></div>
      <div><dt>Service now</dt><dd><Tag tone={SERVICE_STATE_LABEL[incident.service_state][0]}>{SERVICE_STATE_LABEL[incident.service_state][1]}</Tag></dd></div>
    </dl>}
    <Problem>{error}</Problem>
  </div>;
}

function ExperimentRecord({ item, live, mayStop, refresh }: {
  item: Experiment; live: boolean; mayStop: boolean; refresh: () => void;
}) {
  const { busy, error, run } = useAction();
  const [tone, label, meaning] = EXPERIMENT_STATE[item.state];
  return <article className="record stack">
    <div className="case-line"><h3>{item.scenario_id.replaceAll("_", " ").toLowerCase()}</h3><Tag tone={tone}>{label}</Tag></div>
    <p className="quiet-note">{meaning} {item.detail}</p>
    <dl className="facts">
      <div><dt>Environment</dt><dd>{item.environment}</dd></div>
      <div><dt>Authorized by</dt><dd>{item.authorized_by}</dd></div>
      <div><dt>Started (UTC)</dt><dd>{formatUtcTimestamp(item.started_at)}</dd></div>
      <div><dt>{item.finished_at ? "Finished (UTC)" : "Ends (UTC)"}</dt><dd>{formatUtcTimestamp(item.finished_at ?? item.ends_at)}</dd></div>
    </dl>
    <p className="quiet-note">Reason: {item.reason}. Experiment <code>{item.experiment_id}</code></p>
    {item.incident_ids.length ? <>
      <p>Incidents that opened here during the experiment. The match is in time, not a proven cause.</p>
      {item.incident_ids.map((id) => <ObservedIncident key={id} id={id} live={live} />)}
    </> : <p>{item.finished_at ? "No incident opened during this experiment." : "No incident recorded for this experiment yet."}</p>}
    {mayStop && item.state === "running" && <div><button className="control" disabled={!!busy} onClick={async () => {
      await run("stop", () => v2Api.stopExperiment(item.experiment_id)); refresh();
    }}>Stop experiment</button></div>}
    <Problem>{error}</Problem>
  </article>;
}
