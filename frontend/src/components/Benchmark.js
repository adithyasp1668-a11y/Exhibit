"use client";

import Link from "next/link";
import { useState } from "react";

// Snapshot of docs/LIVE_CHECK.md, also available as /gemini-s01.md.
const runs = [
  { name: "Full telemetry", service: "productcatalogservice", cause: "latency",
    refs: "TRACE-1, TRACE-2, MET-1, MET-2, MET-3",
    seconds: 14.7, tokens: 11654, usd: 0.005720, confidence: 90 },
  { name: "Jaeger offline", service: "frontend", cause: "downstream_cascade",
    refs: "MET-4, LOG-3",
    seconds: 9.2, tokens: 11992, usd: 0.006068, confidence: 65 },
];

const metrics = [
  { key: "seconds", label: "Time", max: 20, format: n => n + " s",
    note: "The faster run missed the cause. Time measures the investigation, excluding remediation." },
  { key: "tokens", label: "Tokens", max: 15000, format: n => n.toLocaleString("en-US"),
    note: "Both runs used more than 10,000 tokens, our proposed target for average usage." },
  { key: "usd", label: "Est. cost", max: 0.008, format: n => "$" + n.toFixed(6),
    note: "Estimated USD for investigation calls only. Preflight and Copilot are excluded." },
  { key: "confidence", label: "Confidence", max: 100, format: n => n + "%",
    note: "Gemini reported 65% confidence in the incorrect diagnosis. Confidence is a model estimate, not measured accuracy." },
];

export default function Benchmark({ mock }) {
  const [metric, select] = useState(metrics[0]);
  return (
    <section id="benchmark" aria-labelledby="benchmark-title" className="pb-24 pt-8 text-white">
      <p className="font-mono text-xs tracking-wider text-blue-300">BENCHMARK / S01 · 13 DEC 2026</p>
      <h2 id="benchmark-title" className="my-3 text-3xl font-semibold tracking-tight sm:text-4xl">
        One alert, two diagnoses
      </h2>
      <p className="max-w-3xl text-slate-300">
        We injected latency into productcatalogservice in a simulator and ran Gemini 3.5 Flash Lite twice.
        Only the run with traces identified both the service and the fault.
      </p>
      <div className="mt-7 rounded-2xl border border-white/10 bg-[#0d1421] p-4 sm:p-7">
        <div role="group" aria-label="Compare runs by" className="flex flex-wrap gap-2">
          {metrics.map(item => (
            <button key={item.key} aria-pressed={metric === item} onClick={() => select(item)}
              className="cursor-pointer rounded-lg border border-white/15 px-3 py-2 text-sm hover:bg-white/10 aria-pressed:border-blue-400 aria-pressed:bg-blue-500/20 aria-pressed:text-blue-200">
              {item.label}
            </button>
          ))}
        </div>
        <div aria-live="polite" aria-atomic="true" className="mt-6">
          {runs.map(run => {
            const hit = run.service === "productcatalogservice" && run.cause === "latency";
            const value = run[metric.key];
            return (
              <div key={run.name} className="mb-6">
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <h3 className="font-medium">{run.name}</h3>
                  <span className="font-mono text-lg">{metric.format(value)}</span>
                </div>
                <div className="my-2 h-2 overflow-hidden rounded-full bg-white/10">
                  <div className={`h-full rounded-full motion-safe:transition-[width] ${hit ? "bg-blue-400" : "bg-amber-300"}`}
                    style={{ width: (100 * value / metric.max) + "%" }} />
                </div>
                <p className="text-sm text-slate-300 [overflow-wrap:anywhere]">
                  <strong className={hit ? "text-blue-300" : "text-amber-300"}>{hit ? "Match" : "Miss"}</strong>
                  {" · "}{run.service} / {run.cause}
                </p>
              </div>
            );
          })}
          <p className="text-sm text-slate-300">
            <span className="mr-3 inline-block font-mono text-xs text-slate-400">0 – {metric.format(metric.max)}</span>
            {metric.note}
          </p>
        </div>
        <details className="mt-5 border-t border-white/10 pt-4 text-sm">
          <summary className="cursor-pointer text-blue-200">Evidence and scoring method</summary>
          <div className="mt-3 space-y-2 text-slate-300">
            <p>We scored the first diagnosis against the injected service and fault type. Each investigation used five model requests and ten tool calls.</p>
            {runs.map(run => <p key={run.name}>{run.name} · {run.refs}</p>)}
            <p>All cited exhibits were retrievable. This check alone cannot establish whether each claim follows from its evidence.</p>
          </div>
        </details>
      </div>
      <p className="mt-5 max-w-3xl text-sm text-slate-400">
        Two recorded runs on the same synthetic case cannot establish overall accuracy or prove that missing traces caused the miss.
      </p>
      <div className="mt-4 flex flex-wrap gap-5 text-sm text-blue-300">
        <a href="/gemini-s01.md" download>Download run notes (.md) ↓</a>
        <Link href="/evaluation">{mock ? "Explore sample evaluation" : "Open workspace evaluation"} →</Link>
      </div>
    </section>
  );
}
