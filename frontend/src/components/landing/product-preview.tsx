"use client";

import { useState } from "react";
import {
  Activity,
  AlertTriangle,
  Bot,
  CheckCircle2,
  Clock3,
  GitBranch,
  Link2,
  ShieldCheck,
  Sparkles,
  Workflow,
} from "lucide-react";

type PreviewTab = "investigation" | "autopilot" | "workflows";
type ProviderId = "gemini" | "openai";

const EVIDENCE_CLAIMS = [
  {
    id: "TRACE-2",
    source: "Jaeger trace",
    text: "checkout → payment RPC timed out after 844 ms on port 50059",
    verified: true,
  },
  {
    id: "DIFF-9",
    source: "K8s rollout #42",
    text: "PAYMENT_SVC_ADDR changed from :50051 to :50059 4m before alert",
    verified: true,
  },
  {
    id: "LOG-14",
    source: "Loki logs",
    text: "14 consecutive ECONNREFUSED entries from checkout-service",
    verified: true,
  },
  {
    id: "HYP-4",
    source: "Unverified guess",
    text: "Possible upstream DNS cache jitter — no matching metric spike",
    verified: false,
  },
] as const;

const AUTOPILOT_CHECKS = [
  { label: "Single root cause identified", detail: "payment-service config drift" },
  { label: "Verified rollout diff linked", detail: "DIFF-9 · revision #42" },
  { label: "No linked fix in progress", detail: "INC-2026-042 grouped safely" },
  { label: "Trial on copy passed", detail: "p95 dropped 892 ms → 38 ms" },
  { label: "Kubernetes dry run accepted", detail: "Scoped rollback only" },
] as const;

const WORKFLOW_ROWS = [
  {
    id: "ord-8841",
    flow: "checkout v1",
    steps: [
      { name: "Payment", state: "ok" as const },
      { name: "Inventory", state: "ok" as const },
      { name: "Shipping", state: "rejected" as const },
    ],
    outcome: "Safe to review retry · payment preserved",
  },
  {
    id: "sub-104",
    flow: "subscription v1",
    steps: [
      { name: "Payment", state: "ok" as const },
      { name: "Activation", state: "rejected" as const },
    ],
    outcome: "Explicit rejection · no duplicate charge",
  },
  {
    id: "ord-8847",
    flow: "checkout v1",
    steps: [
      { name: "Payment", state: "ok" as const },
      { name: "Shipping", state: "timeout" as const },
    ],
    outcome: "Uncertain timeout · reconcile before retrying",
  },
] as const;

export function ProductPreview() {
  const [tab, setTab] = useState<PreviewTab>("investigation");
  const [provider, setProvider] = useState<ProviderId>("gemini");

  return (
    <div className="ex-console" aria-label="Interactive Exhibit workspace preview">
      <div className="ex-console-chrome">
        <div className="ex-console-dots" aria-hidden="true">
          <span />
          <span />
          <span />
        </div>
        <div className="ex-console-url">
          <span>production</span>
          <span className="ex-slash">/</span>
          <strong>INC-2026-041</strong>
          <span className="ex-pill-live">Sample walkthrough</span>
        </div>
        <div className="ex-console-tabs" role="tablist" aria-label="Preview modes">
          <button
            type="button"
            role="tab"
            aria-selected={tab === "investigation"}
            data-active={tab === "investigation"}
            onClick={() => setTab("investigation")}
          >
            <Activity size={13} aria-hidden="true" />
            <span>Investigation</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "autopilot"}
            data-active={tab === "autopilot"}
            onClick={() => setTab("autopilot")}
          >
            <Bot size={13} aria-hidden="true" />
            <span>Autopilot</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "workflows"}
            data-active={tab === "workflows"}
            onClick={() => setTab("workflows")}
          >
            <Workflow size={13} aria-hidden="true" />
            <span>Workflows</span>
          </button>
        </div>
      </div>

      <div className="ex-console-body">
        {tab === "investigation" && (
          <div className="ex-inv-view">
            <aside className="ex-inv-sidebar">
              <div className="ex-inv-block">
                <span className="ex-kicker">Provider</span>
                <div className="ex-provider-switch" role="radiogroup" aria-label="AI reasoning provider">
                  <button
                    type="button"
                    role="radio"
                    aria-checked={provider === "gemini"}
                    data-active={provider === "gemini"}
                    onClick={() => setProvider("gemini")}
                  >
                    Gemini
                  </button>
                  <button
                    type="button"
                    role="radio"
                    aria-checked={provider === "openai"}
                    data-active={provider === "openai"}
                    onClick={() => setProvider("openai")}
                  >
                    OpenAI
                  </button>
                </div>
              </div>

              <div className="ex-inv-block">
                <span className="ex-kicker">Ranked causes</span>
                <div className="ex-cause-card" data-top="true">
                  <div className="ex-cause-head">
                    <span className="ex-rank">#1</span>
                    <strong>payment-service</strong>
                  </div>
                  <p>Misconfigured port in rollout #42</p>
                  <span className="ex-tag-good">3 cited exhibits</span>
                </div>
                <div className="ex-cause-card">
                  <div className="ex-cause-head">
                    <span className="ex-rank">#2</span>
                    <strong>checkout-service</strong>
                  </div>
                  <p>Downstream 502 caller symptom</p>
                  <span className="ex-tag-muted">Dependent impact</span>
                </div>
              </div>

              <div className="ex-inv-linked">
                <Link2 size={13} aria-hidden="true" />
                <span>Linked with INC-2026-042 · same rollout</span>
              </div>
            </aside>

            <div className="ex-inv-main">
              <div className="ex-inv-header">
                <div>
                  <span className="ex-kicker">
                    <Sparkles size={12} aria-hidden="true" />
                    Read-only analysis · {provider === "gemini" ? "gemini-3.5-flash-lite" : "gpt-4.1-mini"}
                  </span>
                  <h3>checkout p95 latency spiked to 892 ms</h3>
                </div>
                <div className="ex-inv-stats">
                  <div>
                    <span>p95</span>
                    <strong>892 ms</strong>
                  </div>
                  <div>
                    <span>Threshold</span>
                    <strong>250 ms</strong>
                  </div>
                </div>
              </div>

              <ul className="ex-claim-list">
                {EVIDENCE_CLAIMS.map((claim) => (
                  <li key={claim.id} data-verified={claim.verified}>
                    <span className="ex-claim-id">{claim.id}</span>
                    <div className="ex-claim-copy">
                      <strong>{claim.source}</strong>
                      <p>{claim.text}</p>
                    </div>
                    <span className="ex-claim-state">
                      {claim.verified ? (
                        <>
                          <CheckCircle2 size={13} aria-hidden="true" />
                          Verified
                        </>
                      ) : (
                        <>
                          <AlertTriangle size={13} aria-hidden="true" />
                          Unproven
                        </>
                      )}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        )}

        {tab === "autopilot" && (
          <div className="ex-auto-view">
            <div className="ex-auto-head">
              <div>
                <span className="ex-kicker">
                  <ShieldCheck size={13} aria-hidden="true" />
                  Plain-code limits gate · autopilot_policy.py
                </span>
                <h3>Rollback payment-service to revision #41</h3>
              </div>
              <span className="ex-badge-orange">All 5 checks passed</span>
            </div>

            <div className="ex-check-grid">
              {AUTOPILOT_CHECKS.map((check, index) => (
                <div key={check.label} className="ex-check-card">
                  <span className="ex-check-num">0{index + 1}</span>
                  <div>
                    <strong>{check.label}</strong>
                    <span>{check.detail}</span>
                  </div>
                  <CheckCircle2 size={15} className="ex-check-ok" aria-hidden="true" />
                </div>
              ))}
            </div>

            <div className="ex-watch-bar">
              <div className="ex-watch-copy">
                <Clock3 size={15} aria-hidden="true" />
                <span>
                  <strong>5-minute recovery watch</strong> · polling every 15s · any regression or
                  human action stops automation
                </span>
              </div>
              <span className="ex-watch-pill">
                <GitBranch size={13} aria-hidden="true" />
                Hand over to human
              </span>
            </div>
          </div>
        )}

        {tab === "workflows" && (
          <div className="ex-wf-view">
            <div className="ex-auto-head">
              <div>
                <span className="ex-kicker">
                  <Workflow size={13} aria-hidden="true" />
                  V2 Workflow Ledger · read-only preview
                </span>
                <h3>Affected transactions &amp; Business Recovery Gap</h3>
              </div>
              <div className="ex-gap-chip">
                <span>Recovery gap</span>
                <strong>29 min</strong>
              </div>
            </div>

            <div className="ex-wf-list">
              {WORKFLOW_ROWS.map((row) => (
                <div key={row.id} className="ex-wf-row">
                  <div className="ex-wf-id">
                    <strong>{row.id}</strong>
                    <span>{row.flow}</span>
                  </div>
                  <div className="ex-wf-steps">
                    {row.steps.map((step) => (
                      <span key={step.name} className="ex-wf-step" data-state={step.state}>
                        {step.name}
                      </span>
                    ))}
                  </div>
                  <span className="ex-wf-outcome">{row.outcome}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
