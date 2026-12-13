"use client";

import { useEffect, useRef, useState } from "react";

const options = ["Accept", "Correct", "Reject"];
const citation = "font-mono text-xs tracking-wider text-blue-300";
const panel = "min-w-0 rounded-2xl border border-white/10 bg-[#0d1421] p-4 sm:p-7 space-y-5";
const button = "cursor-pointer rounded-lg border border-white/15 px-3 py-2 text-sm hover:bg-white/10 aria-pressed:border-blue-400 aria-pressed:bg-blue-500/20 aria-pressed:text-blue-200";
const primary = "cursor-pointer rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium hover:bg-blue-500 disabled:opacity-50 disabled:cursor-default";
const field = "mt-2 block w-full rounded-lg border border-white/15 bg-black/25 p-3 text-white";

function Evidence({ cause, change, log, metric }) {
  const [index, select] = useState(0);
  const diff = change.diff[0];
  return <article className={panel}>
    <p className={citation}>01 / INSPECT EVIDENCE</p>
    <h3 className="text-xl font-medium">{cause.summary}</h3>
    <div className="flex flex-wrap gap-2">
      {[change, log, metric].map((item, i) =>
        <button className={button} key={item.id} aria-pressed={index === i} onClick={() => select(i)}>
          {["Change", "Logs", "Errors"][i]} · {item.id}
        </button>)}
    </div>
    <div aria-live="polite" className="space-y-4">
      <p className="text-sm text-slate-300">{cause.claims[index].text}</p>
      <div className="space-y-3 rounded-xl bg-black/35 p-4 font-mono text-xs leading-5">
        {index === 0 && <>
          <p>{change.timestamp} · {change.actor}</p>
          <p>{diff.key}</p>
          <p className="text-rose-300">− {diff.before}</p>
          <p className="text-emerald-300">+ {diff.after}</p>
        </>}
        {index === 1 && log.lines.map(line => <p key={line.pod}>
          <span className="block text-rose-300">{line.timestamp} · {line.pod}</span>{line.message}
        </p>)}
        {index === 2 && metric.series.map(point => <div key={point.time} className="flex items-center gap-3">
          {point.time}
          <div className="flex-1 rounded bg-white/10"><div className="h-2 rounded bg-blue-400" style={{width: point.value + "%"}} /></div>
          {point.value}%
        </div>)}
      </div>
    </div>
  </article>;
}

function Decision({ action, diff }) {
  const [choice, choose] = useState("");
  const [reason, explain] = useState("");
  const [correction, correct] = useState("");
  const [stage, advance] = useState("review");
  const heading = useRef(null);
  useEffect(() => {
    if (stage !== "review") heading.current?.focus({ preventScroll: true });
  }, [stage]);
  const editing = stage === "review";
  const done = ["Approved", "Blocked", "Closed"].includes(stage);
  return <>
    <div role="status" className="space-y-2">
      <p className={citation}>{editing ? "02 / REVIEW DIAGNOSIS" : done ? "SAMPLE RESULT" : "03 / REVIEW ROLLBACK"}</p>
      <h3 ref={heading} tabIndex={-1} className="text-xl font-medium">{editing ? "Does the evidence support this diagnosis?" :
        stage === "Closed" ? "Rollback withheld" : done ? "Rollback · " + stage : "Diagnosis accepted"}</h3>
      {!editing && <div className="text-sm text-slate-300">
        <p>{choice} · {reason}</p>
        {choice === "Correct" && <p>Revised diagnosis · {correction}</p>}
        {stage === "Closed" ? <p>A new investigation is needed before a fix can proceed.</p> : <p className="mt-4">{action.description}</p>}
        {done && <p className="mt-4 text-blue-200">Simulation complete. Nothing was executed or saved.</p>}
      </div>}
    </div>
    {editing && <>
      <div className="flex flex-wrap gap-2">{options.map(option =>
        <button key={option} className={button} aria-pressed={choice === option} onClick={() => choose(option)}>{option}</button>)}</div>
      {choice === "Correct" && <label className="block text-sm">Revised diagnosis
        <input className={field} value={correction} onChange={e => correct(e.target.value)} />
      </label>}
      <label className="block text-sm">Reason for your decision
        <textarea className={field} rows={2} value={reason} onChange={e => explain(e.target.value)} placeholder="Which detail influenced your decision?" />
      </label>
      <button className={primary} disabled={!choice || !reason.trim() || (choice === "Correct" && !correction.trim())}
        onClick={() => advance(choice === "Accept" ? "proposal" : "Closed")}>Confirm review</button>
    </>}
    {stage === "proposal" && <button className={primary} onClick={() => advance("preview")}>Preview simulated dry run</button>}
    {stage === "preview" && <div className="rounded-lg bg-black/30 p-4 text-sm">
      <p className={citation}>SIMULATED DRY RUN</p>
      <code className="my-3 block">{action.command}</code>
      Expected change · {diff.after} → {diff.before}
    </div>}
    {!editing && !done && <div className="flex flex-wrap gap-2">
      {stage === "preview" && <button className={primary} onClick={() => advance("Approved")}>Approve rollback</button>}
      <button className={button} onClick={() => advance("Blocked")}>Block rollback</button>
    </div>}
  </>;
}

export default function ReviewLab({ incident, change, log, metric }) {
  const [attempt, reset] = useState(0);
  return <section id="review" className="scroll-mt-6 pb-24 pt-10 text-white [overflow-wrap:anywhere]">
    <p className={citation}>SAMPLE CASE / {incident.id}</p>
    <h2 className="my-3 text-3xl font-semibold tracking-tight sm:text-4xl">Would you roll back this deployment?</h2>
    <p className="mb-7 text-slate-400">Inspect the payment failure and decide what happens next. This practice review saves nothing and never contacts a cluster.</p>
    <div className="grid items-start gap-5 lg:grid-cols-2">
      <Evidence cause={incident.causes[0]} change={change} log={log} metric={metric} />
      <article className={panel}>
        <Decision key={attempt} action={incident.proposed_action} diff={change.diff[0]} />
        <div><button className="cursor-pointer text-sm text-slate-400 hover:text-white" onClick={() => reset(attempt + 1)}>↺ Reset review</button></div>
      </article>
    </div>
  </section>;
}
