"use client";

import Image from "next/image";
import Link from "next/link";
import { useEffect, useState } from "react";
import {
  ArrowRight,
  Check,
  ChevronDown,
  Copy,
  Menu,
  ShieldCheck,
  Terminal,
  X,
} from "lucide-react";
import {
  AUTOPILOT_PILLARS,
  AUTOPILOT_STAGES,
  BENTO_FEATURES,
  FAQ_ITEMS,
  NAV_LINKS,
  STACK_LOGOS,
  TEAM,
  type TierId,
} from "./content";
import { IntegrationSection } from "./integration-section";
import { Preloader } from "./preloader";
import { PricingSection, RequestAccessModal } from "./pricing-section";
import { ProductPreview } from "./product-preview";

export function SaaSLanding() {
  const [scrolled, setScrolled] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [modalTier, setModalTier] = useState<TierId | null>(null);
  const [openFaq, setOpenFaq] = useState<number>(0);
  const [copiedDemo, setCopiedDemo] = useState(false);

  const copyDemoCmd = async () => {
    try {
      await navigator.clipboard.writeText("./demo.sh");
      setCopiedDemo(true);
      window.setTimeout(() => setCopiedDemo(false), 1800);
    } catch {
      setCopiedDemo(false);
    }
  };

  useEffect(() => {
    const read = () => setScrolled(window.scrollY > 24);
    read();
    window.addEventListener("scroll", read, { passive: true });
    return () => window.removeEventListener("scroll", read);
  }, []);

  useEffect(() => {
    if (!menuOpen) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMenuOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [menuOpen]);

  return (
    <div className="ex-page" data-scrolled={scrolled}>
      <Preloader />

      <header className="ex-nav">
        <div className="ex-wrap ex-nav-inner">
          <Link href="/" className="ex-brand" aria-label="Exhibit home">
            <Image src="/brand/lockup.png" alt="Exhibit" width={1680} height={320} priority />
          </Link>

          <nav className="ex-nav-links" aria-label="Primary">
            {NAV_LINKS.map((link) => (
              <a key={link.href} href={link.href}>
                {link.label}
              </a>
            ))}
          </nav>

          <div className="ex-nav-actions">
            <Link href="/overview" className="ex-nav-signin">
              Open app
            </Link>
            <button
              type="button"
              className="ex-nav-cta"
              onClick={() => setModalTier("standard")}
            >
              <span>Request pilot</span>
              <ArrowRight size={14} aria-hidden="true" />
            </button>
            <button
              type="button"
              className="ex-menu-btn"
              aria-label={menuOpen ? "Close menu" : "Open menu"}
              aria-expanded={menuOpen}
              aria-controls="ex-mobile-nav"
              onClick={() => setMenuOpen((prev) => !prev)}
            >
              {menuOpen ? <X size={19} aria-hidden="true" /> : <Menu size={19} aria-hidden="true" />}
            </button>
          </div>
        </div>
      </header>

      {menuOpen && (
        <nav id="ex-mobile-nav" className="ex-mobile-nav" aria-label="Mobile navigation">
          {NAV_LINKS.map((link) => (
            <a key={link.href} href={link.href} onClick={() => setMenuOpen(false)}>
              {link.label}
            </a>
          ))}
          <Link href="/overview" onClick={() => setMenuOpen(false)}>
            Open workspace
          </Link>
          <button
            type="button"
            className="ex-btn-primary ex-mobile-cta"
            onClick={() => {
              setMenuOpen(false);
              setModalTier("standard");
            }}
          >
            <span>Request pilot access</span>
            <ArrowRight size={15} aria-hidden="true" />
          </button>
        </nav>
      )}

      <main>
        {/* ---------- Hero ---------- */}
        <section className="ex-hero">
          <div className="ex-hero-bg" aria-hidden="true" />
          <div className="ex-wrap ex-hero-inner">
            <div className="ex-hero-copy">
              <a href="#autopilot" className="ex-announcement">
                <span className="ex-dot" aria-hidden="true" />
                <span>Exhibit V2 · Controlled Autopilot &amp; Multi-Step Workflows</span>
                <ArrowRight size={12} aria-hidden="true" />
              </a>

              <h1>
                Trace the fault.
                <br />
                <span>Prove the fix.</span>
              </h1>

              <p className="ex-hero-sub">
                Evidence-backed incident investigation for cloud teams. Correlate metrics, logs,
                traces, and changes with Gemini or OpenAI — anchor every claim to telemetry, and
                deploy only within the limits you set.
              </p>

              <div className="ex-hero-ctas">
                <Link href="/overview" className="ex-btn-primary">
                  <span>Open workspace</span>
                  <ArrowRight size={16} aria-hidden="true" />
                </Link>
                <button
                  type="button"
                  className="ex-btn-secondary"
                  onClick={() => setModalTier("standard")}
                >
                  Request pilot access
                </button>
                <button
                  type="button"
                  className="ex-cli-pill"
                  onClick={copyDemoCmd}
                  aria-label="Copy offline demo command"
                >
                  <Terminal size={13} aria-hidden="true" />
                  <code>./demo.sh</code>
                  {copiedDemo ? (
                    <Check size={13} className="ex-cli-ok" aria-hidden="true" />
                  ) : (
                    <Copy size={13} aria-hidden="true" />
                  )}
                </button>
              </div>

              <div className="ex-trust-line">
                <span>
                  <ShieldCheck size={14} aria-hidden="true" />
                  Read-only telemetry connector
                </span>
                <span>Gemini &amp; OpenAI</span>
                <span>No changes outside your limits</span>
                <span>MIT Open Core</span>
              </div>
            </div>

            <ProductPreview />
          </div>
        </section>

        {/* ---------- Stack Strip ---------- */}
        <section className="ex-logos" aria-label="Supported observability and AI stack">
          <div className="ex-wrap">
            <p className="ex-logos-label">Works with the stack you already run</p>
            <ul>
              {STACK_LOGOS.map((name) => (
                <li key={name}>{name}</li>
              ))}
            </ul>
          </div>
        </section>

        {/* ---------- Bento Product Capabilities ---------- */}
        <section id="product" className="ex-section ex-bento" aria-labelledby="product-title">
          <div className="ex-wrap">
            <div className="ex-section-head">
              <div>
                <p className="ex-eyebrow">Platform capabilities</p>
                <h2 id="product-title">Built for incidents where guessing is expensive.</h2>
              </div>
              <p className="ex-lead">
                Six tightly scoped layers turn noisy alerts into verified root causes, coordinated
                recovery decisions, and measurable customer outcomes.
              </p>
            </div>

            <div className="ex-bento-grid">
              {BENTO_FEATURES.map((item) => (
                <article
                  key={item.id}
                  className="ex-bento-card"
                  data-span={item.span ?? "normal"}
                  data-accent={item.accent ?? "light"}
                >
                  <div className="ex-bento-top">
                    <span className="ex-bento-tag">{item.tag}</span>
                    <span className="ex-maturity" data-status={item.status}>
                      {item.status}
                    </span>
                  </div>
                  <h3>{item.title}</h3>
                  <p>{item.description}</p>
                  {item.id === "proof" && (
                    <div className="ex-bento-artifact" aria-hidden="true">
                      <span className="ex-art-ok">MET-3 · latency 892 ms</span>
                      <span className="ex-art-ok">DIFF-9 · port :50059</span>
                      <span className="ex-art-ok">LOG-14 · ECONNREFUSED</span>
                      <span className="ex-art-warn">HYP-4 · unproven guess</span>
                    </div>
                  )}
                  {item.id === "workflows" && (
                    <div className="ex-bento-artifact" aria-hidden="true">
                      <span className="ex-art-neutral">checkout.yaml v1</span>
                      <span className="ex-art-ok">payment ✓</span>
                      <span className="ex-art-bad">shipping rejected</span>
                      <span className="ex-art-warn">timeout → reconcile</span>
                    </div>
                  )}
                  <div className="ex-bento-foot">
                    <code>{item.module}</code>
                  </div>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* ---------- Dark Control Plane: Controlled Autopilot ---------- */}
        <section id="autopilot" className="ex-autopilot" aria-labelledby="autopilot-title">
          <div className="ex-wrap">
            <div className="ex-auto-shell">
              <div className="ex-auto-intro">
                <div>
                  <p className="ex-eyebrow ex-eyebrow-dark">Controlled autopilot</p>
                  <h2 id="autopilot-title">The AI suggests. Plain rules and people decide.</h2>
                </div>
                <p>
                  When enabled with <code>EXHIBIT_AUTOPILOT=1</code>, Exhibit takes one clear
                  incident from alert to recovery — strictly inside hard-coded limits. Every other
                  case waits for a human reviewer.
                </p>
              </div>

              <ol className="ex-pipeline" aria-label="Autopilot execution flow">
                {AUTOPILOT_STAGES.map((stage) => (
                  <li key={stage.step}>
                    <span className="ex-pipe-num">{stage.step}</span>
                    <strong>{stage.title}</strong>
                    <span>{stage.detail}</span>
                  </li>
                ))}
              </ol>

              <div className="ex-fallback-strip">
                <span className="ex-fallback-dot" aria-hidden="true" />
                <span>
                  Any missing signal, failed limit, conflicting rollout, backend restart, or human
                  edit immediately stops automation and hands the incident to a reviewer.
                </span>
              </div>

              <div className="ex-pillar-grid">
                {AUTOPILOT_PILLARS.map((pillar) => (
                  <article key={pillar.title} className="ex-pillar">
                    <h3>{pillar.title}</h3>
                    <p>{pillar.body}</p>
                  </article>
                ))}
              </div>
            </div>
          </div>
        </section>

        {/* ---------- 5-Step Integration Guide ---------- */}
        <IntegrationSection />

        {/* ---------- Plans & Tiers ---------- */}
        <PricingSection onRequestTier={(tier) => setModalTier(tier)} />

        {/* ---------- FAQ ---------- */}
        <section id="faq" className="ex-section ex-faq" aria-labelledby="faq-title">
          <div className="ex-wrap ex-faq-layout">
            <div>
              <p className="ex-eyebrow">FAQ</p>
              <h2 id="faq-title">Questions teams ask first.</h2>
              <p className="ex-lead">
                Straight answers about read-only boundaries, AI providers, V2 workflows, and pilot
                safety.
              </p>
            </div>

            <div className="ex-faq-list">
              {FAQ_ITEMS.map((item, index) => {
                const open = openFaq === index;
                return (
                  <div key={item.q} className="ex-faq-item" data-open={open}>
                    <h3>
                      <button
                        type="button"
                        aria-expanded={open}
                        onClick={() => setOpenFaq(open ? -1 : index)}
                      >
                        <span>{item.q}</span>
                        <ChevronDown size={17} aria-hidden="true" />
                      </button>
                    </h3>
                    <div className="ex-faq-answer">
                      <p>{item.a}</p>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </section>

        {/* ---------- Final CTA ---------- */}
        <section className="ex-final-cta">
          <div className="ex-wrap">
            <div className="ex-cta-card">
              <div>
                <p className="ex-eyebrow ex-eyebrow-dark">Ready to inspect?</p>
                <h2>Stop guessing during outages.</h2>
                <p>
                  Open the live workspace, connect your telemetry in five steps, or start a
                  read-only Shadow Mode pilot with zero production writes.
                </p>
              </div>
              <div className="ex-cta-buttons">
                <Link href="/overview" className="ex-btn-primary">
                  <span>Open workspace</span>
                  <ArrowRight size={16} aria-hidden="true" />
                </Link>
                <button
                  type="button"
                  className="ex-btn-dark-ghost"
                  onClick={() => setModalTier("standard")}
                >
                  Request pilot access
                </button>
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="ex-footer">
        <div className="ex-wrap ex-footer-top">
          <div className="ex-footer-brand">
            <Image src="/brand/lockup-dark.png" alt="Exhibit" width={1680} height={320} />
            <p>Every diagnosis comes with its evidence.</p>
          </div>
          <div className="ex-footer-cols">
            <div>
              <h3>Product</h3>
              <a href="#product">Capabilities</a>
              <a href="#autopilot">Controlled autopilot</a>
              <a href="#pricing">Plans &amp; tiers</a>
              <a href="#faq">FAQ</a>
            </div>
            <div>
              <h3>Workspace</h3>
              <Link href="/overview">Overview</Link>
              <Link href="/incidents">Incidents</Link>
              <Link href="/fault-dna">Fault DNA</Link>
              <Link href="/workflows">Workflows</Link>
            </div>
            <div>
              <h3>Setup</h3>
              <a href="#integrate">Integration guide</a>
              <Link href="/integrations">Data sources</Link>
              <Link href="/settings">Settings</Link>
            </div>
          </div>
        </div>
        <div className="ex-wrap ex-footer-bottom">
          <span>
            Built in Bengaluru by Team Telepath · {TEAM.join(", ")}
          </span>
          <span>MIT License</span>
        </div>
      </footer>

      {modalTier && (
        <RequestAccessModal
          tier={modalTier}
          onSelectTier={setModalTier}
          onClose={() => setModalTier(null)}
        />
      )}
    </div>
  );
}
