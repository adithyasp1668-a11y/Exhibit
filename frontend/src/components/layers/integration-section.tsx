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
    <section id="integrate" className="lx-solid lx-integrate" aria-labelledby="integrate-title">
      <div className="lx-wrap">
        <div className="lx-section-head">
          <div>
            <p className="lx-eyebrow">Integration guide</p>
            <h2 id="integrate-title">Five steps to connect your system.</h2>
          </div>
          <p className="lx-lead">
            Attach Exhibit to your existing metrics, logs, traces, and business events with
            outbound, read-only access. Validate findings in Shadow Mode before granting any
            recovery permission.
          </p>
        </div>

        <ol className="lx-arch-strip" aria-label="Read-only data flow">
          {ARCHITECTURE_FLOW.map((node, index) => (
            <li key={node.title} className="lx-arch-node">
              <div>
                <span className="lx-arch-index">0{index + 1}</span>
                <strong>{node.title}</strong>
                <span>{node.detail}</span>
              </div>
              {index < ARCHITECTURE_FLOW.length - 1 && (
                <ChevronRight className="lx-arch-arrow" size={16} aria-hidden="true" />
              )}
            </li>
          ))}
        </ol>

        <div className="lx-int-grid">
          <div className="lx-int-steps" role="tablist" aria-label="Integration steps">
            {INTEGRATION_STEPS.map((step, index) => {
              const active = index === selectedIndex;
              return (
                <button
                  key={step.id}
                  id={`int-tab-${step.id}`}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  aria-controls={`int-panel-${step.id}`}
                  className="lx-int-tab"
                  data-active={active}
                  onClick={() => setSelectedIndex(index)}
                >
                  <span className="lx-int-num">{step.number}</span>
                  <span className="lx-int-tab-copy">
                    <strong>{step.title}</strong>
                    <span className="lx-int-duration">{step.duration}</span>
                  </span>
                  <ArrowRight className="lx-int-chevron" size={16} aria-hidden="true" />
                </button>
              );
            })}
          </div>

          <div
            id={`int-panel-${current.id}`}
            role="tabpanel"
            aria-labelledby={`int-tab-${current.id}`}
            className="lx-int-panel"
          >
            <div className="lx-int-meta">
              <div className="lx-int-meta-top">
                <span className="lx-int-step-pill">
                  Step {current.number} of 0{INTEGRATION_STEPS.length}
                </span>
                <span className="lx-int-time">{current.duration}</span>
              </div>
              <h3>{current.title}</h3>
              <p>{current.summary}</p>
              <ul className="lx-int-highlights">
                {current.highlights.map((item) => (
                  <li key={item}>
                    <Check size={15} aria-hidden="true" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="lx-code-card">
              <div className="lx-code-head">
                <span className="lx-code-file">
                  <Terminal size={14} aria-hidden="true" />
                  <span>{current.fileLabel}</span>
                </span>
                <button
                  type="button"
                  className="lx-copy-btn"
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

            <div className="lx-int-foot">
              <div className="lx-int-guarantee">
                <ShieldCheck size={16} aria-hidden="true" />
                <span>{current.guarantee}</span>
              </div>
              <div className="lx-int-nav">
                <button
                  type="button"
                  className="lx-step-nav-btn"
                  disabled={selectedIndex === 0}
                  onClick={() => setSelectedIndex((i) => Math.max(0, i - 1))}
                >
                  Previous
                </button>
                {selectedIndex < INTEGRATION_STEPS.length - 1 ? (
                  <button
                    type="button"
                    className="lx-step-nav-btn lx-step-nav-next"
                    onClick={() =>
                      setSelectedIndex((i) => Math.min(INTEGRATION_STEPS.length - 1, i + 1))
                    }
                  >
                    Next step
                    <ArrowRight size={14} aria-hidden="true" />
                  </button>
                ) : (
                  <Link className="lx-step-nav-btn lx-step-nav-next" href="/integrations">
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
