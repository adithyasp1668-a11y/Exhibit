"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import styles from "./InvestigationReplay.module.css";

const stages = [
  ["Alert", "The storefront gets slower", "The alert tells us where customers felt the delay. Which service kept them waiting?"],
  ["Collect", "Follow the request", "Gemini requests a service map, traces, latency metrics, logs and Kubernetes events. Each tool returns a summary for this case."],
  ["Isolate", "One call dominates the trace", "GetProduct accounts for 94.6% of this request. The catalog’s own p95 latency rose at the same time."],
  ["Check", "Cross-check the evidence", "The frontend warned about a deadline. Kubernetes recorded no catalog restarts. That narrows the search, but neither observation proves a network fault."],
  ["Rank", "Compare possible causes", "The model ranks network delay first. Scores describe individual hypotheses and do not need to add up to 100%."],
  ["Review", "An engineer decides", "CPU throttling was never measured. Check container metrics before accepting the proposed cause. No change has been made."],
];

function MetricPlot({ metric }) {
  const peak = Math.max(...metric.series.map(point => point.value));
  const minutes = metric.series.map(({ time }) => {
    const [hour, minute] = time.split(":").map(Number);
    return hour * 60 + minute;
  });
  const duration = minutes.at(-1) - minutes[0];
  const points = metric.series.map(({ value }, i) =>
    `${(minutes[i] - minutes[0]) * 480 / duration},${95 - value * 85 / peak}`
  ).join(" ");
  return (
    <figure className={styles.plot}>
      <figcaption>{metric.id} · Catalog p95 <strong>{metric.baseline} → {metric.anomaly_peak}</strong></figcaption>
      <svg viewBox="0 0 480 100" preserveAspectRatio="none" aria-hidden="true">
        <path d="M0 25H480M0 50H480M0 75H480" stroke="#26354c" />
        <polygon points={`0,100 ${points} 480,100`} fill="#397dff22" />
        <polyline points={points} stroke="#69b7ff" strokeWidth="2.5" strokeLinejoin="round" fill="none" vectorEffect="non-scaling-stroke" />
      </svg>
      <div><span>{metric.series[0].time} UTC</span><span>{metric.series.at(-1).time} UTC</span></div>
    </figure>
  );
}

function Evidence({ step, incident, trace, metric, log, event, mock }) {
  switch (step) {
    case 0:
      return <>
        <div className={styles.alert}>{incident.alert_name} · Critical</div>
        <p className={styles.value}>{incident.observed_value}</p>
        <p>Frontend p95 · Alert threshold {incident.threshold}</p>
      </>;
    case 1:
      return incident.tool_log.map(entry => (
        <div className={styles.row} key={entry.step}>
          <code>{entry.tool}</code><span>{entry.exhibits.join(", ") || "Service map"}</span>
        </div>
      ));
    case 2:
      return <>
        <div className={styles.row}>
          <span>{trace.id} · GetProduct</span>
          <strong>{trace.spans.find(s => s.service === metric.service).duration_ms} / {trace.total_duration_ms} ms</strong>
        </div>
        <MetricPlot metric={metric} />
      </>;
    case 3:
      return [log, event].map(source => {
        const record = source.lines?.[0] ?? source.events[0];
        return <div className={styles.record} key={source.id}>
          <code>{source.id} · {record.timestamp ?? record.time}</code>
          <p>{record.message}</p>
        </div>;
      });
    case 4:
      return incident.causes.map(cause => (
        <div className={styles.rank} key={cause.rank}>
          <div>{cause.rank}. {cause.summary}<strong>{Math.round(cause.confidence * 100)}%</strong></div>
          <div aria-hidden="true"><span className="ex-meter-fill" style={{ width: cause.confidence * 100 + "%" }} /></div>
        </div>
      ));
    case 5:
      return <>
        <code>Awaiting review</code>
        <p className={styles.verdict}>Catalog network delay remains a hypothesis.</p>
        <Link className="ex-btn ex-btn-primary text-sm rounded-md py-2 px-4" href={mock ? "/incidents/" + incident.id : "/incidents"}>
          {mock ? "Review sample case" : "Open workspace"} →
        </Link>
      </>;
  }
}

export default function InvestigationReplay(props) {
  const [step, setStep] = useState(0);
  const [playing, setPlaying] = useState(false);
  const last = stages.length - 1;
  const [label, title, description] = stages[step];

  function jump(index) {
    setPlaying(false);
    setStep(index);
  }

  useEffect(() => {
    if (!playing) return;
    const timer = setTimeout(() => {
      if (step + 1 === last) setPlaying(false);
      setStep(step + 1);
    }, 5000);
    return () => clearTimeout(timer);
  }, [step, playing, last]);

  return (
    <section id="walkthrough" className={styles.replay} aria-labelledby="replay-title">
      <header>
        <div>
          <h3 id="replay-title">Investigation walkthrough</h3>
          <p>Sample data · No live Gemini requests</p>
        </div>
        <button className={styles.play} type="button" onClick={() => {
          if (step === last) setStep(0);
          setPlaying(!playing);
        }}>
          <svg width="14" height="14" viewBox="0 0 14 14" fill="currentColor" aria-hidden="true">
            <path d={playing ? "M2 1H6V13H2ZM8 1H12V13H8Z" : "M2 1 13 7 2 13Z"} />
          </svg>
          {playing ? "Pause" : step === last ? "Restart" : step ? "Resume" : "Play"}
        </button>
      </header>
      <div className={styles.steps} role="group" aria-label="Investigation steps">
        {stages.map(([name], index) => (
          <button type="button" key={name} aria-current={step === index ? "step" : undefined}
            data-past={index < step} onClick={() => jump(index)}>
            <span>0{index + 1}</span> {name}
          </button>
        ))}
      </div>
      <div className={styles.scene} key={step}>
        <div>
          <code>Step {step + 1} / {stages.length} · {label}</code>
          <h4>{title}</h4>
          <p>{description}</p>
        </div>
        <div className={styles.evidence}><Evidence step={step} {...props} /></div>
      </div>
      <footer>
        <button type="button" disabled={!step} onClick={() => jump(step - 1)}>← Previous</button>
        <span role="status">Step {step + 1} of {stages.length}<span className="sr-only"> · {title}</span></span>
        <button type="button" disabled={step === last} onClick={() => jump(step + 1)}>Next →</button>
      </footer>
    </section>
  );
}
