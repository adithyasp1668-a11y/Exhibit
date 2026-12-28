"use client";

import Link from "next/link";
import { useState } from "react";
import {
  ArrowRight,
  Check,
  ChevronRight,
  Copy,
  ShieldCheck,
  Terminal,
} from "lucide-react";
import { ARCHITECTURE_FLOW, INTEGRATION_STEPS } from "./content";

export function IntegrationSection() {
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const current = INTEGRATION_STEPS[selectedIndex];

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(current.code);
      setCopiedId(current.id);
      window.setTimeout(() => {
        setCopiedId((prev) => (prev === current.id ? null : prev));
      }, 2000);
    } catch {
      setCopiedId(null);
    }
  };

  return (
    <section id="integrate" className="ex-section ex-integrate" aria-labelledby="integrate-title">
      <div className="ex-wrap">
        <div className="ex-section-head">
          <div>
            <p className="ex-eyebrow">Integration guide</p>
            <h2 id="integrate-title">Five steps to connect your system.</h2>
          </div>
          <p className="ex-lead">
            Attach Exhibit to your existing metrics, logs, traces, and business events with
            outbound, read-only access. Validate findings in Shadow Mode before granting any
            recovery permission.
          </p>
        </div>

        <ol className="ex-arch-strip" aria-label="Read-only data flow">
          {ARCHITECTURE_FLOW.map((node, index) => (
            <li key={node.title} className="ex-arch-node">
              <div>
                <span className="ex-arch-index">0{index + 1}</span>
                <strong>{node.title}</strong>
                <span>{node.detail}</span>
              </div>
              {index < ARCHITECTURE_FLOW.length - 1 && (
                <ChevronRight className="ex-arch-arrow" size={16} aria-hidden="true" />
              )}
            </li>
          ))}
        </ol>

        <div className="ex-int-grid">
          <div className="ex-int-steps" role="tablist" aria-label="Integration steps">
            {INTEGRATION_STEPS.map((step, index) => {
              const active = index === selectedIndex;
              return (
                <button
                  key={step.id}
                  id={`ex-int-tab-${step.id}`}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  aria-controls={`ex-int-panel-${step.id}`}
                  className="ex-int-tab"
                  data-active={active}
                  onClick={() => setSelectedIndex(index)}
                >
                  <span className="ex-int-num">{step.number}</span>
                  <span className="ex-int-tab-copy">
                    <strong>{step.title}</strong>
                    <span className="ex-int-duration">{step.duration}</span>
                  </span>
                  <ArrowRight className="ex-int-chevron" size={15} aria-hidden="true" />
                </button>
              );
            })}
          </div>

          <div
            id={`ex-int-panel-${current.id}`}
            role="tabpanel"
            aria-labelledby={`ex-int-tab-${current.id}`}
            className="ex-int-panel"
          >
            <div className="ex-int-meta">
              <div className="ex-int-meta-top">
                <span className="ex-step-pill">
                  Step {current.number} of 0{INTEGRATION_STEPS.length}
                </span>
                <span className="ex-int-time">{current.duration}</span>
              </div>
              <h3>{current.title}</h3>
              <p>{current.summary}</p>
              <ul className="ex-int-highlights">
                {current.highlights.map((item) => (
                  <li key={item}>
                    <Check size={14} aria-hidden="true" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="ex-code-card">
              <div className="ex-code-head">
                <span className="ex-code-file">
                  <Terminal size={13} aria-hidden="true" />
                  <span>{current.fileLabel}</span>
                </span>
                <button
                  type="button"
                  className="ex-copy-btn"
                  onClick={handleCopy}
                  aria-label={`Copy snippet for ${current.title}`}
                >
                  {copiedId === current.id ? (
                    <>
                      <Check size={13} aria-hidden="true" />
                      <span>Copied</span>
                    </>
                  ) : (
                    <>
                      <Copy size={13} aria-hidden="true" />
                      <span>Copy</span>
                    </>
                  )}
                </button>
              </div>
              <pre>
                <code>{current.code}</code>
              </pre>
            </div>

            <div className="ex-int-foot">
              <div className="ex-int-guarantee">
                <ShieldCheck size={16} aria-hidden="true" />
                <span>{current.guarantee}</span>
              </div>
              <div className="ex-int-nav">
                <button
                  type="button"
                  className="ex-btn-outline-sm"
                  disabled={selectedIndex === 0}
                  onClick={() => setSelectedIndex((i) => Math.max(0, i - 1))}
                >
                  Previous
                </button>
                {selectedIndex < INTEGRATION_STEPS.length - 1 ? (
                  <button
                    type="button"
                    className="ex-btn-dark-sm"
                    onClick={() =>
                      setSelectedIndex((i) => Math.min(INTEGRATION_STEPS.length - 1, i + 1))
                    }
                  >
                    Next step
                    <ArrowRight size={14} aria-hidden="true" />
                  </button>
                ) : (
                  <Link className="ex-btn-dark-sm" href="/integrations">
                    Check live sources
                    <ArrowRight size={14} aria-hidden="true" />
                  </Link>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
