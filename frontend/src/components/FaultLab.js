"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { labStatus, startLab, revealLab, clearLab } from "@/api";
import { useBackend } from "@/lib/backend";

export default function FaultLab({onChange}) {
  const {config, reviewer} = useBackend();
  const [open, toggle] = useState(false);
  if (config?.data_source !== "simulated") return null;
  return <section className="ex-panel rounded-xl p-4 text-sm">
    {config.offline_demo && <p className="mb-3 text-muted">
      <strong className="text-ice">Demo store</strong> · Fictional orders and services. Local rules generate findings and example confidence scores. Gemini is off.
    </p>}
    <button className="text-ice font-semibold" aria-expanded={open} onClick={()=>toggle(!open)}>
      Fault Lab · Local simulator {open ? "−" : "+"}
    </button>
    {open && (reviewer ? <Exercise key={reviewer} onChange={onChange}/> :
      <p className="mt-3">Sign in as a reviewer to run an exercise.</p>)}
  </section>;
}

function Exercise({onChange}) {
  const [state, set] = useState(null);
  const [choice, select] = useState("blind");
  const [result, show] = useState(null);
  const [error, report] = useState("");
  const [busy, wait] = useState(false);

  useEffect(() => {
    let active = true;
    labStatus().then(data => {if(active) set(data);}).catch(e => {if(active) report(e.message);});
    return () => {active = false;};
  }, []);

  async function run(action) {
    wait(true);
    report("");
    show(null);
    try {
      if (action === "reveal") {
        show(await revealLab(state.incident));
        return;
      }
      if (action === "start") await startLab(choice);
      if (action === "clear") await clearLab(state.incident || "orphan");
      set(await labStatus());
      await onChange();
    } catch(e) {
      report(e.message);
    } finally {
      wait(false);
    }
  }

  const style = "ex-btn min-h-10 px-3 rounded-lg";
  return <fieldset disabled={busy} className="flex flex-wrap items-center gap-3 mt-3 min-w-0">
    <p className="w-full text-muted">Synthetic telemetry only. Starting or clearing resets simulator history. Run the investigation inside the case, then return here to reveal the cause.</p>
    {state && !state.active && <>
      <select className="ex-well max-w-full min-h-10 rounded-lg px-2" aria-label="Exercise" value={choice} onChange={e=>select(e.target.value)}>
        <option value="blind">Blind · random exercise</option>
        {Object.entries(state.options).map(([id,name])=><option key={id} value={id}>{id} · {name}</option>)}
      </select>
      <button className={style} onClick={()=>run("start")}>Approve simulation and create case</button>
    </>}
    {state?.active && <>
      {state.incident && <Link className="text-ice underline" href={"/incidents/"+state.incident}>Open {state.incident} · {state.status}</Link>}
      <button className={style} disabled={!state.can_reveal} onClick={()=>run("reveal")}>Reveal cause</button>
      <button className={style} disabled={state.status==="investigating"} onClick={()=>run("clear")}>Clear exercise and reset simulator</button>
    </>}
    <button className={style} onClick={()=>run("refresh")}>Refresh lab</button>
    {error && <p className="text-critical" role="alert">{error}</p>}
    {result && <p className="w-full ex-well rounded-lg p-3" role="status">
      {result.name} · {result.service} · {result.cause_type} · {result.inconclusive ? "Inconclusive" : result.rank ? "Matched rank "+result.rank : "Miss"}
    </p>}
  </fieldset>;
}
