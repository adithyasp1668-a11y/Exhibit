"use client";

import { useEffect, useState } from "react";
import styles from "./ServiceNetwork.module.css";

const services = {
  frontend: { label: "Frontend", side: "entry" },
  currencyservice: { label: "Currency", side: "upper", path: "M106 153V108L225 49H415L534 108V153" },
  productcatalogservice: { label: "Catalog", side: "lower", path: "M106 153L106 250 316 355H422L534 411" },
  recommendationservice: { label: "Recommendations", side: "left", path: "M106 153 53 180V344L106 371V411" },
};

// Give short spans time to be read while cycling automatically.
const sequence = ["frontend", "currencyservice", "productcatalogservice", "recommendationservice", "return"];

export default function ServiceNetwork({ trace, children }) {
  const [preview, setPreview] = useState(null);
  const [step, setStep] = useState(0);
  const returning = preview === null && sequence[step] === "return";
  const active = preview ?? (returning ? "productcatalogservice" : sequence[step]);

  useEffect(() => {
    if (preview !== null) return;
    if (typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) {
      return;
    }
    const timer = setTimeout(() => {
      setStep((prev) => (prev + 1) % sequence.length);
    }, returning ? 2000 : 1450);
    return () => clearTimeout(timer);
  }, [step, returning, preview]);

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
                <path d={path} strokeWidth={lit ? 2 : 1.5} opacity={lit ? 0.88 : 0.55} />
                {lit && (
                  <path
                    key={String(returning)}
                    className={styles.packet}
                    d={path}
                    pathLength="100"
                    strokeWidth="4"
                    strokeLinecap="round"
                    strokeDasharray="4 100"
                    style={{ animationDirection: returning ? "reverse" : "normal" }}
                  />
                )}
              </g>
            );
          })}
        </svg>
        {trace.spans.map(({ service, status, duration_ms }) => (
          <button
            key={service}
            type="button"
            className={`${styles.node} ${styles[services[service].side]}`}
            data-slow={status === "slow"}
            data-lit={active === service || (returning && service === "frontend")}
            aria-pressed={active === service}
            onPointerEnter={(event) => { if (event.pointerType === "mouse") setPreview(service); }}
            onPointerLeave={() => setPreview(null)}
            onFocus={() => setPreview(service)}
            onBlur={() => setPreview(null)}
            onClick={() => setPreview((cur) => (cur === service ? null : service))}
          >
            <span>{services[service].label}</span>
            <strong>{duration_ms} ms</strong>
          </button>
        ))}
      </div>
    </section>
  );
}
