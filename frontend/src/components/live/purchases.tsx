"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { request } from "@/lib/live/client";
import { useLoad, useSignIn } from "./provider";
import { Problem, SignInFirst, Waiting } from "./bits";
import { CaseMap } from "./case-map";
import type { Edge } from "@/lib/live/types";

type Order = {
  incident_id: string | null;
  transaction_id: string; state: string; revision: number; trace_id: string;
  amount_minor: number | null; exposure_minor: number; payment_count: number;
  shipment_count: number; action_id: string | null; operation_state: string | null;
  steps: {event_type: string; observed_at: string; service: string; operation: string; trace_id: string}[];
};
export type Ledger = {items: Order[]; affected: number; currency: string; exposure_minor: number; recovered_minor: number};
type Plan = {
  action_id: string; preview_ref: string; target_revision: string; expires_at: string;
  checks: string[]; estimated_effect: {max_shipments: number; new_payments: number};
};
type Investigation = {
  finding: {outcome: string; model_status: string; summary: string; critical_ids: string[];
    hypotheses: {service: string; fault_type: string; supporting_ids: string[]; contradicting_ids: string[]}[];
    missing_checks: string[]; next_check: string | null;
    sensitivity: {omitted_source: string | null; omitted_evidence_id: string | null; outcome: string}[]};
  edges: Edge[];
  evidence: {evidence_id: string; source: string; query: string; service: string; value: number|null; status: string}[];
};
const base = "/api/v1/orders";
const usd = new Intl.NumberFormat("en-US",{style:"currency",currency:"USD"});
export const money = (minor: number | null) => minor == null ? "Unknown" : usd.format(minor/100);
const label = (value: string) => value.replaceAll("_"," ");
const SENSITIVITY: Record<string,string> = {stable:"same cause",changed:"a different cause leads",inconclusive:"no clear cause"};

/** The order ledger, refreshed while a reviewer is signed in. */
export function useLedger() {
  const {reviewer} = useSignIn();
  const ledger = useLoad(reviewer?.name ?? null,()=>request<Ledger>(base));
  const {reload} = ledger;
  useEffect(()=>{
    if (!reviewer) return;
    const timer=setInterval(reload,30000);
    return ()=>clearInterval(timer);
  },[reviewer,reload]);
  return {...ledger,reviewer};
}

function Details({order,refresh}:{order: Order; refresh: () => void}) {
  const [plan,setPlan] = useState<Plan>();
  const [reason,setReason] = useState("");
  const [busy,setBusy] = useState("");
  const [error,setError] = useState("");
  const [dna,setDna] = useState<Investigation>();
  const path = base+"/"+order.transaction_id;
  const action = order.action_id ?? plan?.action_id;
  const approved = order.operation_state === "approved";

  async function run(step: string) {
    setBusy(step);
    setError("");
    try {
      if (step==="investigate") {
        setDna(await request<Investigation>(path+"/investigate",{method:"POST"},65000));
      } else if (step==="preview") {
        setPlan(await request<Plan>(path+"/preview",{method:"POST"},35000));
      } else {
        await request(path+"/actions/"+action+"/"+step,{
          method:"POST",
          headers: step==="execute" && action ? {"Idempotency-Key":action} : {},
          body: step==="approve" && plan ? JSON.stringify({
            preview_ref:plan.preview_ref,target_revision:plan.target_revision,
            accept_rejection:true,reason,
          }):undefined,
        },60000);
        setPlan(undefined);
        refresh();
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Check the order again.");
      if (step==="execute" || step==="verify") refresh();
    } finally { setBusy(""); }
  }

  return <article className="check-item">
    <h3>{money(order.amount_minor)} · {label(order.state)}</h3>
    <p>Order <code>{order.transaction_id}</code></p>
    {order.incident_id && <Link className="control" href={"/incidents/"+order.incident_id}>Open linked incident</Link>}
    <p>{order.payment_count} recorded payments · {order.shipment_count} recorded shipments</p>
    <details>
      <summary>Checkout history · {order.revision} events</summary>
      <ol>{order.steps.map((s,i)=><li key={i}>
        {new Date(s.observed_at).toISOString().slice(11,23)} UTC · {s.service} · {label(s.event_type.toLowerCase())}
        <p className="quiet-note">Trace {s.trace_id}</p>
      </li>)}</ol>
    </details>
    <button className="control" disabled={!!busy} onClick={()=>run("investigate")}>Investigate with Fault DNA</button>
    {dna && <section>
      <h3>{dna.finding.outcome} · {label(dna.finding.model_status)}</h3>
      <p>{dna.finding.summary}</p>
      {dna.finding.hypotheses.map(h=><p key={h.service+h.fault_type}>{h.service} · {label(h.fault_type)} · {h.supporting_ids.length} supporting · {h.contradicting_ids.length} contradicting</p>)}
      {dna.evidence.map(e=><p key={e.evidence_id}>{dna.finding.critical_ids.includes(e.evidence_id) ? "Critical · " : ""}{e.source} · {e.service} · {label(e.query)} = {e.value ?? e.status}</p>)}
      {dna.finding.sensitivity.filter(s=>s.omitted_source).map(s=><p key={s.omitted_source}>Without {s.omitted_source} · {SENSITIVITY[s.outcome] ?? label(s.outcome)}</p>)}
      {dna.finding.missing_checks.length>0 && <><h3>Not checked</h3>
        <ul className="plain-list">{dna.finding.missing_checks.map(c=><li key={c}>{label(c)}</li>)}</ul></>}
      {dna.finding.next_check && <p>Check next: {label(dna.finding.next_check)}</p>}
      {dna.edges.length>0 && <CaseMap edges={dna.edges}/>}
    </section>}
    {order.state==="rejected" && !plan && <>
      <p>Payment recorded. Shipping rejected before dispatch. Verify the saved order and service health before retrying.</p>
      <button className="control" disabled={!!busy} onClick={()=>run("preview")}>Preview shipment retry</button>
    </>}
    {plan && order.state==="rejected" && <section>
      <h3>One shipping retry</h3>
      <p>At most {plan.estimated_effect.max_shipments} shipment · {plan.estimated_effect.new_payments} new charges</p>
      <p>Checked {plan.checks.join(", ")}. Expires {new Date(plan.expires_at).toLocaleTimeString()}.</p>
      <p className="quiet-note">Shipping revision {plan.target_revision}</p>
      <label>Review reason <input className="control" value={reason} onChange={e=>setReason(e.target.value)} /></label>
      <button className="control" disabled={!!busy || reason.trim().length<5} onClick={()=>run("approve")}>Accept rejection evidence and approve retry</button>
      <button className="control" disabled={!!busy} onClick={()=>setPlan(undefined)}>Cancel</button>
    </section>}
    {approved && <button className="control" disabled={!!busy} onClick={()=>run("execute")}>Execute approved shipping retry</button>}
    {order.operation_state==="submitted" && <button className="control" disabled={!!busy} onClick={()=>run("verify")}>Verify shipment without resending</button>}
    {order.state==="manual_review" && <p>Uncertain outcome or conflicting evidence. Reconcile manually before any action.</p>}
    {busy && <p role="status">Working on {busy}…</p>}
    <Problem>{error}</Problem>
  </article>;
}

export function Purchases({incident}:{incident?: string}){
  const {reviewer} = useSignIn();
  const {data,error,reload} = useLoad(reviewer?.name ?? null,()=>request<Ledger>(base));
  const health = useLoad(reviewer?.name ?? null,()=>request<{checked_at:string}>(base+"/health"));
  const refreshHealth=health.reload;
  const [selected,select] = useState("");
  useEffect(()=>{
    if (!reviewer) return;
    const timer=setInterval(()=>{reload(); refreshHealth();},10000);
    return ()=>clearInterval(timer);
  },[reviewer,reload,refreshHealth]);
  if (!reviewer) return <SignInFirst>Sign in to review customer orders and payment exposure.</SignInFirst>;
  if (error) return <Problem>{error}</Problem>;
  if (!data) return <Waiting title="Loading orders">Reading the transaction journal…</Waiting>;
  const status=<p className="quiet-note">{health.data ?
    "Shipping healthy · checked "+new Date(health.data.checked_at).toLocaleTimeString() :
    health.error ? "Shipping readiness unverified · review service health and active alerts" : "Checking shipping health…"}</p>;
  if (incident) {
    const linked=data.items.find(o=>o.incident_id===incident);
    return linked ? <>{status}<Details key={linked.transaction_id+":"+linked.revision} order={linked} refresh={reload}/></> :
      <p className="quiet-note">No matching order received.</p>;
  }
  const order=data.items.find(o=>o.transaction_id===selected) ?? data.items.find(o=>o.exposure_minor>0) ?? data.items[0];
  return <div className="case-body">
    {status}
    <dl className="facts">
      <div><dt>Orders recorded</dt><dd>{data.items.length}</dd></div>
      <div><dt>Paid and unresolved</dt><dd>{data.affected}</dd></div>
      <div><dt>Outstanding exposure</dt><dd>{money(data.exposure_minor)}</dd></div>
      <div><dt>Verified recovery</dt><dd>{money(data.recovered_minor)}</dd></div>
    </dl>
    <p className="quiet-note">Synthetic USD orders. A restored service does not close an incomplete order.</p>
    {order ? <>
      <div className="filter-row"><select aria-label="Customer order" value={order.transaction_id} onChange={e=>select(e.target.value)}>
        {data.items.map(o=><option value={o.transaction_id} key={o.transaction_id}>{o.transaction_id.slice(0,8)} · {money(o.amount_minor)} · {label(o.state)}</option>)}
      </select><button className="control" onClick={reload}>Refresh</button></div>
      <Details key={order.transaction_id+":"+order.revision} order={order} refresh={reload}/>
    </> : <Waiting title="No orders received">Check the journal sender and the intake connection.</Waiting>}
  </div>;
}
