"use client";

import { useEffect, useState } from "react";
import styles from "./ServiceNetwork.module.css";

const services = {
  frontend: { label: "Frontend", side: "entry" },
  currencyservice: { label: "Currency", side: "upper", path: "M106 153V108L225 49H415L534 108V153" },
  productcatalogservice: { label: "Catalog", side: "lower", path: "M106 153L106 250 316 355H422L534 411" },
  recommendationservice: { label: "Recommendations", side: "left", path: "M106 153 53 180V344L106 371V411" },
};

// Give short spans time to be read. The labels retain the original durations.
const sequence = ["frontend", "currencyservice", "productcatalogservice", "recommendationservice", "return"];

export default function ServiceNetwork({ trace, children }) {
  const [selection, setSelection] = useState("productcatalogservice");
  const [preview, setPreview] = useState(null);
  const [step, setStep] = useState(null);
  const playing = step !== null;
  const returning = sequence[step] === "return";
  const active = returning ? "productcatalogservice" : sequence[step] ?? preview ?? selection;
  const span = trace.spans.find(item => item.service === active);
  const share = (span.duration_ms / trace.total_duration_ms * 100).toFixed(1);
  const operation = span.operation.split("/").pop();
  const detail = returning
    ? `Catalog took ${share}% of the frontend request`
    : active === "frontend"
      ? "Storefront request exceeded 250 ms"
      : `${operation} · ${share}% of request time`;

  useEffect(() => {
    if (!playing) return;
    const timer = setTimeout(() => {
      if (step + 1 < sequence.length) setStep(step + 1);
      else setStep(null);
    }, returning ? 2000 : 1450);
    return () => clearTimeout(timer);
  }, [playing, step, returning]);

  function select(service) {
    setSelection(service);
    setPreview(null);
    setStep(null);
  }

  return (
    <section className={styles.network} aria-label="Sample service trace">
      <div className={styles.diagram}>
        <div aria-hidden="true" className={styles.stack}>{children}</div>
        <svg aria-hidden="true" className={styles.routes} viewBox="0 0 640 550" fill="none">
          {Object.entries(services).map(([service, { path }]) => {
            if (!path) return null;
            const lit = service === active || active === "frontend";
            return (
              <g key={service} stroke={lit ? (service === "productcatalogservice" ? "#ff849c" : "#72c5ff") : "#344d78"}>
                <path d={path} strokeWidth={lit ? 2 : 1.5} opacity={lit ? .88 : .55} />
                {lit && (
                  <path key={String(returning)} className={styles.packet} d={path} pathLength="100"
                    strokeWidth="4" strokeLinecap="round" strokeDasharray="4 100"
                    style={{ animationDirection: returning ? "reverse" : "normal" }} />
                )}
              </g>
            );
          })}
        </svg>
        {trace.spans.map(({ service, status, duration_ms }) => (
          <button key={service} type="button"
            className={`${styles.node} ${styles[services[service].side]}`}
            data-slow={status === "slow"} data-lit={active === service || (returning && service === "frontend")}
            aria-pressed={active === service} aria-controls="trace-detail"
            onPointerEnter={event => { if (event.pointerType === "mouse" && !playing) setPreview(service); }}
            onPointerLeave={() => setPreview(null)}
            onFocus={() => setPreview(service)} onBlur={() => setPreview(null)}
            onClick={() => select(service)}>
            <span>{services[service].label}</span>
            <strong>{duration_ms} ms</strong>
          </button>
        ))}
      </div>
      <div className={styles.inspector}>
        <div id="trace-detail" aria-live="polite" aria-atomic="true">
          <div className={styles.label}>Sample · {trace.id} / {services[active].label}</div>
          <p>{detail}</p>
        </div>
        <button type="button" className={styles.play}
          onClick={() => {
            if (playing) return select(active);
            setPreview(null);
            setSelection("productcatalogservice");
            setStep(0);
          }}>
          <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true" fill="currentColor">
            <path d={playing ? "M2 2H10V10H2Z" : "M2 1 11 6 2 11Z"} />
          </svg>
          {playing ? "Stop" : "Replay"}
        </button>
      </div>
    </section>
  );
}
