"use client";

import Link from "next/link";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { ArrowRight, Check, ChevronDown, ShieldAlert, X } from "lucide-react";
import { COMPARISON_ROWS, PRICING_TIERS, type TierId } from "./content";

export function RequestAccessModal({
  tier,
  onSelectTier,
  onClose,
}: {
  tier: TierId;
  onSelectTier: (tier: TierId) => void;
  onClose: () => void;
}) {
  const [company, setCompany] = useState("");
  const [email, setEmail] = useState("");
  const [stack, setStack] = useState("Kubernetes + Prometheus / OpenTelemetry");
  const [useCase, setUseCase] = useState("Checkout & payment recovery");
  const [submitted, setSubmitted] = useState(false);
  const emailRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    const frame = window.requestAnimationFrame(() => emailRef.current?.focus());
    return () => {
      window.removeEventListener("keydown", onKey);
      window.cancelAnimationFrame(frame);
    };
  }, [onClose]);

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!email.trim() || !company.trim()) return;
    setSubmitted(true);
  };

  const activeTierMeta = PRICING_TIERS.find((t) => t.id === tier) ?? PRICING_TIERS[1];

  return createPortal(
    <div
      className="ex-modal-backdrop"
      role="presentation"
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div
        className="ex-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="ex-request-title"
      >
        <div className="ex-modal-head">
          <div>
            <p className="ex-eyebrow">Pilot onboarding</p>
            <h3 id="ex-request-title">Request {activeTierMeta.name} access</h3>
          </div>
          <button
            type="button"
            className="ex-modal-close"
            aria-label="Close request access dialog"
            onClick={onClose}
          >
            <X size={18} aria-hidden="true" />
          </button>
        </div>

        {submitted ? (
          <div className="ex-modal-done">
            <span className="ex-done-icon">
              <Check size={20} aria-hidden="true" />
            </span>
            <h4>Request summary ready</h4>
            <p>
              We noted <strong>{company}</strong> ({email}) for the{" "}
              <strong>{activeTierMeta.name}</strong> tier focusing on <strong>{useCase}</strong>{" "}
              with <strong>{stack}</strong>.
            </p>
            <p className="ex-modal-disclaimer">
              This preview does not send external emails or process payments. Explore Exhibit right
              now inside the workspace or run <code>./demo.sh</code> locally.
            </p>
            <div className="ex-modal-actions">
              <Link href="/overview" className="ex-btn-primary" onClick={onClose}>
                Open workspace
              </Link>
              <button type="button" className="ex-btn-outline-sm" onClick={onClose}>
                Close
              </button>
            </div>
          </div>
        ) : (
          <form className="ex-modal-form" onSubmit={handleSubmit}>
            <div className="ex-tier-switch" role="radiogroup" aria-label="Selected tier">
              {(["basic", "standard", "enterprise"] as const).map((tierId) => (
                <button
                  key={tierId}
                  type="button"
                  role="radio"
                  aria-checked={tier === tierId}
                  data-active={tier === tierId}
                  onClick={() => onSelectTier(tierId)}
                >
                  {tierId.charAt(0).toUpperCase() + tierId.slice(1)}
                </button>
              ))}
            </div>

            <label className="ex-field">
              <span>Work email</span>
              <input
                ref={emailRef}
                type="email"
                required
                placeholder="you@company.com"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
              />
            </label>

            <label className="ex-field">
              <span>Company name</span>
              <input
                type="text"
                required
                placeholder="Acme Commerce"
                value={company}
                onChange={(event) => setCompany(event.target.value)}
              />
            </label>

            <div className="ex-field-row">
              <label className="ex-field">
                <span>Primary use case</span>
                <select value={useCase} onChange={(event) => setUseCase(event.target.value)}>
                  <option>Checkout &amp; payment recovery</option>
                  <option>Subscription activation failures</option>
                  <option>Kubernetes incident investigation</option>
                  <option>Shadow Mode evaluation</option>
                </select>
              </label>

              <label className="ex-field">
                <span>Observability stack</span>
                <select value={stack} onChange={(event) => setStack(event.target.value)}>
                  <option>Kubernetes + Prometheus / OpenTelemetry</option>
                  <option>Prometheus + Loki + Jaeger</option>
                  <option>Datadog / Grafana Cloud</option>
                  <option>CloudWatch / Cloud Monitoring</option>
                </select>
              </label>
            </div>

            <div className="ex-modal-actions">
              <button type="submit" className="ex-btn-primary">
                Prepare pilot request
                <ArrowRight size={15} aria-hidden="true" />
              </button>
              <button type="button" className="ex-btn-outline-sm" onClick={onClose}>
                Cancel
              </button>
            </div>
          </form>
        )}
      </div>
    </div>,
    document.body,
  );
}

export function PricingSection({ onRequestTier }: { onRequestTier: (tier: TierId) => void }) {
  const [showMatrix, setShowMatrix] = useState(true);

  return (
    <section id="pricing" className="ex-section ex-pricing" aria-labelledby="pricing-title">
      <div className="ex-wrap">
        <div className="ex-section-head">
          <div>
            <p className="ex-eyebrow">Plans &amp; tiers</p>
            <h2 id="pricing-title">Start read-only. Scale safely.</h2>
          </div>
          <p className="ex-lead">
            Validate Exhibit with zero production writes in Basic, coordinate linked incidents and
            policy-gated fixes in Standard, or deploy Enterprise with dedicated isolation.
          </p>
        </div>

        <div className="ex-tier-grid">
          {PRICING_TIERS.map((tier) => (
            <article
              key={tier.id}
              className="ex-tier-card"
              data-tier={tier.id}
              data-featured={Boolean(tier.featured)}
            >
              <div className="ex-tier-top">
                <div className="ex-tier-heading">
                  <h3>{tier.name}</h3>
                  <span className="ex-tier-badge">{tier.badge}</span>
                </div>
                <div className="ex-tier-price">
                  <strong>{tier.priceLabel}</strong>
                  <span>{tier.priceDetail}</span>
                </div>
                <p className="ex-tier-desc">{tier.description}</p>
              </div>

              <div className="ex-tier-divider" aria-hidden="true" />

              <ul className="ex-tier-list">
                {tier.highlights.map((item) => (
                  <li key={item}>
                    <Check size={15} aria-hidden="true" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>

              <div className="ex-tier-bottom">
                {tier.ctaKind === "workspace" ? (
                  <Link href="/overview" className="ex-tier-cta">
                    <span>{tier.ctaLabel}</span>
                    <ArrowRight size={15} aria-hidden="true" />
                  </Link>
                ) : (
                  <button
                    type="button"
                    className="ex-tier-cta"
                    onClick={() => onRequestTier(tier.id)}
                  >
                    <span>{tier.ctaLabel}</span>
                    <ArrowRight size={15} aria-hidden="true" />
                  </button>
                )}
                <p className="ex-tier-foot">{tier.footnote}</p>
              </div>
            </article>
          ))}
        </div>

        <div className="ex-compare-wrap">
          <button
            type="button"
            className="ex-compare-toggle"
            aria-expanded={showMatrix}
            onClick={() => setShowMatrix((prev) => !prev)}
          >
            <span>Compare entitlements across tiers</span>
            <ChevronDown size={16} data-open={showMatrix} aria-hidden="true" />
          </button>

          {showMatrix && (
            <div className="ex-compare-scroll">
              <table className="ex-compare-table">
                <thead>
                  <tr>
                    <th scope="col">Capability</th>
                    <th scope="col">Basic</th>
                    <th scope="col" className="is-featured">
                      Standard
                    </th>
                    <th scope="col">Enterprise</th>
                  </tr>
                </thead>
                <tbody>
                  {COMPARISON_ROWS.map((row) => (
                    <tr key={row.capability}>
                      <th scope="row">{row.capability}</th>
                      <td>{row.basic}</td>
                      <td className="is-featured">{row.standard}</td>
                      <td>{row.enterprise}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <p className="ex-pricing-note">
          <ShieldAlert size={15} aria-hidden="true" />
          <span>
            No payment processing is active during the pilot. Plan limits and commercial pricing
            are indicative and validated during onboarding. A tier unlocks capabilities — only your
            policy limits and human approval can authorize execution.
          </span>
        </p>
      </div>
    </section>
  );
}
