"use client";

import Link from "next/link";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { ArrowRight, Check, ChevronDown, ShieldAlert, X } from "lucide-react";
import { COMPARISON_ROWS, PRICING_TIERS, type TierId } from "./content";

export function PricingSection() {
  const [selectedTier, setSelectedTier] = useState<TierId | null>(null);
  const [showMatrix, setShowMatrix] = useState(true);
  const [company, setCompany] = useState("");
  const [email, setEmail] = useState("");
  const [stack, setStack] = useState("Kubernetes + Prometheus / OpenTelemetry");
  const [useCase, setUseCase] = useState("Checkout & payment recovery");
  const [submitted, setSubmitted] = useState(false);
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const emailRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (!selectedTier) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setSelectedTier(null);
        setSubmitted(false);
      }
    };
    window.addEventListener("keydown", onKey);
    const frame = window.requestAnimationFrame(() => emailRef.current?.focus());
    return () => {
      window.removeEventListener("keydown", onKey);
      window.cancelAnimationFrame(frame);
    };
  }, [selectedTier]);

  const closeModal = () => {
    setSelectedTier(null);
    setSubmitted(false);
    window.requestAnimationFrame(() => triggerRef.current?.focus());
  };

  const openModal = (tier: TierId, button: HTMLButtonElement) => {
    triggerRef.current = button;
    setSelectedTier(tier);
    setSubmitted(false);
  };

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!email.trim() || !company.trim()) return;
    setSubmitted(true);
  };

  const activeTierMeta = PRICING_TIERS.find((t) => t.id === selectedTier);

  return (
    <section id="pricing" className="lx-solid lx-pricing" aria-labelledby="pricing-title">
      <div className="lx-wrap">
        <div className="lx-section-head">
          <div>
            <p className="lx-eyebrow">Plans &amp; tiers</p>
            <h2 id="pricing-title">Built for safe rollout.</h2>
          </div>
          <p className="lx-lead">
            Start read-only in Basic, expand to policy-gated approvals in Standard, or deploy
            Enterprise with dedicated isolation and custom recovery adapters.
          </p>
        </div>

        <div className="lx-tier-grid">
          {PRICING_TIERS.map((tier) => (
            <article
              key={tier.id}
              className="lx-tier-card"
              data-tier={tier.id}
              data-featured={Boolean(tier.featured)}
            >
              <div className="lx-tier-top">
                <div className="lx-tier-heading">
                  <h3>{tier.name}</h3>
                  <span className="lx-tier-badge">{tier.badge}</span>
                </div>
                <div className="lx-tier-price">
                  <strong>{tier.priceLabel}</strong>
                  <span>{tier.priceDetail}</span>
                </div>
                <p className="lx-tier-desc">{tier.description}</p>
              </div>

              <div className="lx-tier-divider" aria-hidden="true" />

              <ul className="lx-tier-list">
                {tier.highlights.map((item) => (
                  <li key={item}>
                    <Check size={15} aria-hidden="true" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>

              <div className="lx-tier-bottom">
                {tier.ctaKind === "workspace" ? (
                  <Link href="/overview" className="lx-tier-cta">
                    <span>{tier.ctaLabel}</span>
                    <ArrowRight size={16} aria-hidden="true" />
                  </Link>
                ) : (
                  <button
                    type="button"
                    className="lx-tier-cta"
                    onClick={(event) => openModal(tier.id, event.currentTarget)}
                  >
                    <span>{tier.ctaLabel}</span>
                    <ArrowRight size={16} aria-hidden="true" />
                  </button>
                )}
                <p className="lx-tier-foot">{tier.footnote}</p>
              </div>
            </article>
          ))}
        </div>

        <div className="lx-compare-wrap">
          <button
            type="button"
            className="lx-compare-toggle"
            aria-expanded={showMatrix}
            onClick={() => setShowMatrix((prev) => !prev)}
          >
            <span>Compare entitlements across tiers</span>
            <ChevronDown size={16} data-open={showMatrix} aria-hidden="true" />
          </button>

          {showMatrix && (
            <div className="lx-compare-scroll">
              <table className="lx-compare-table">
                <thead>
                  <tr>
                    <th scope="col">Capability</th>
                    <th scope="col">Basic</th>
                    <th scope="col" className="is-featured">Standard</th>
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

        <p className="lx-pricing-note">
          <ShieldAlert size={15} aria-hidden="true" />
          <span>
            No payment processing is active during the pilot. Plan limits and commercial pricing
            are indicative and validated during onboarding. A tier enables capabilities — only your
            customer policy can authorize execution: a person approves each fix, or you turn on
            automatic fixes within fixed limits.
          </span>
        </p>
      </div>

      {selectedTier && activeTierMeta && createPortal(
        <div
          className="lx-modal-backdrop"
          role="presentation"
          onClick={(event) => {
            if (event.target === event.currentTarget) closeModal();
          }}
        >
          <div
            className="lx-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="request-access-title"
          >
            <div className="lx-modal-head">
              <div>
                <p className="lx-eyebrow">Pilot onboarding</p>
                <h3 id="request-access-title">Request {activeTierMeta.name} access</h3>
              </div>
              <button
                type="button"
                className="lx-modal-close"
                aria-label="Close request access dialog"
                onClick={closeModal}
              >
                <X size={18} aria-hidden="true" />
              </button>
            </div>

            {submitted ? (
              <div className="lx-modal-done">
                <span className="lx-done-icon">
                  <Check size={22} aria-hidden="true" />
                </span>
                <h4>Request summary ready</h4>
                <p>
                  We noted <strong>{company}</strong> ({email}) for the{" "}
                  <strong>{activeTierMeta.name}</strong> tier focusing on{" "}
                  <strong>{useCase}</strong> with <strong>{stack}</strong>.
                </p>
                <p className="lx-modal-disclaimer">
                  This local preview does not send external emails or process payments. To explore
                  Exhibit right now, open the workspace or run <code>./demo.sh</code> locally.
                </p>
                <div className="lx-modal-actions">
                  <Link href="/overview" className="lx-button lx-button-compact" onClick={closeModal}>
                    Open the workspace
                  </Link>
                  <button type="button" className="lx-step-nav-btn" onClick={closeModal}>
                    Close
                  </button>
                </div>
              </div>
            ) : (
              <form className="lx-modal-form" onSubmit={handleSubmit}>
                <div className="lx-tier-switch" role="radiogroup" aria-label="Selected tier">
                  {(["basic", "standard", "enterprise"] as const).map((tierId) => (
                    <button
                      key={tierId}
                      type="button"
                      role="radio"
                      aria-checked={selectedTier === tierId}
                      data-active={selectedTier === tierId}
                      onClick={() => setSelectedTier(tierId)}
                    >
                      {tierId.charAt(0).toUpperCase() + tierId.slice(1)}
                    </button>
                  ))}
                </div>

                <label className="lx-field">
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

                <label className="lx-field">
                  <span>Company name</span>
                  <input
                    type="text"
                    required
                    placeholder="Acme Commerce"
                    value={company}
                    onChange={(event) => setCompany(event.target.value)}
                  />
                </label>

                <div className="lx-field-row">
                  <label className="lx-field">
                    <span>Primary use case</span>
                    <select value={useCase} onChange={(event) => setUseCase(event.target.value)}>
                      <option>Checkout &amp; payment recovery</option>
                      <option>Subscription activation failures</option>
                      <option>Kubernetes incident investigation</option>
                      <option>Shadow Mode evaluation</option>
                    </select>
                  </label>

                  <label className="lx-field">
                    <span>Observability stack</span>
                    <select value={stack} onChange={(event) => setStack(event.target.value)}>
                      <option>Kubernetes + Prometheus / OpenTelemetry</option>
                      <option>Prometheus + Loki + Jaeger</option>
                      <option>Datadog / Grafana Cloud</option>
                      <option>CloudWatch / Cloud Monitoring</option>
                    </select>
                  </label>
                </div>

                <div className="lx-modal-actions">
                  <button type="submit" className="lx-button lx-button-compact">
                    Prepare pilot request
                    <ArrowRight size={15} aria-hidden="true" />
                  </button>
                  <button type="button" className="lx-step-nav-btn" onClick={closeModal}>
                    Cancel
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>,
        document.body,
      )}
    </section>
  );
}
