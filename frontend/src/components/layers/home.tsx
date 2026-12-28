"use client";

import Image from "next/image";
import Link from "next/link";
import { ArrowRight, Menu, X } from "lucide-react";
import { type CSSProperties, useEffect, useRef, useState } from "react";
import { FEATURES, HERO_METRICS, STATEMENT, TEAM, TECHNOLOGIES } from "./content";
import { IntegrationSection } from "./integration-section";
import { PricingSection } from "./pricing-section";
import type { Pose } from "./stage";

const SEEN = "exibit.layers-intro";
const HERO: Pose = { spread: 0.12, active: -1, lift: 0.42, distance: 12.4, shift: 0.22, flip: 0 };
const APART: Pose = { spread: 1, active: 0, lift: 0.3, distance: 18, shift: 0.22, flip: 0 };
const BACK: Pose = { spread: 0, active: -1, lift: 0, distance: 12, shift: 0, flip: 0.5 };
const CLOSE: Pose = { ...HERO, spread: 0 };

const WORDS = STATEMENT.split(" ");

const mix = (a: Pose, b: Pose, t: number): Pose => ({
  spread: a.spread + (b.spread - a.spread) * t,
  active: b.active,
  lift: a.lift + (b.lift - a.lift) * t,
  distance: a.distance + (b.distance - a.distance) * t,
  shift: a.shift + (b.shift - a.shift) * t,
  flip: a.flip + (b.flip - a.flip) * t,
});

const NAV_LINKS = [
  { href: "#features", label: "Features" },
  { href: "#integrate", label: "Integrate" },
  { href: "#pricing", label: "Plans" },
  { href: "#technologies", label: "Stack" },
  { href: "#team", label: "Team" },
] as const;

export function LayersHome() {
  const root = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [open, setOpen] = useState(false);
  const [noStage, setNoStage] = useState(false);
  const [active, setActive] = useState(0);
  const [scrolled, setScrolled] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    const read = () => setScrolled(scrollY > 48);
    read();
    addEventListener("scroll", read, { passive: true });
    return () => removeEventListener("scroll", read);
  }, []);

  useEffect(() => {
    if (!menuOpen) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMenuOpen(false);
    };
    addEventListener("keydown", onKey);
    return () => removeEventListener("keydown", onKey);
  }, [menuOpen]);

  useEffect(() => {
    const page = root.current;
    const surface = canvas.current;
    if (!page || !surface) return;
    const quiet = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const mobile = window.innerWidth < 960;
    let seen = false;
    try {
      seen = sessionStorage.getItem(SEEN) === "1";
    } catch {}

    let gone = false;
    let raf = 0;
    let undo = () => {};
    const stay = quiet || seen || mobile;
    if (!stay) document.documentElement.classList.add("layers-hold");
    const reveal = () => {
      document.documentElement.classList.remove("layers-hold");
      setOpen(true);
      try {
        sessionStorage.setItem(SEEN, "1");
      } catch {}
    };
    // Whatever happens to the 3D, the page itself always opens.
    const fallback = window.setTimeout(reveal, stay ? 0 : 7000);

    import("./stage")
      .then(async ({ createStage, clamp, smooth }) => {
        const font = getComputedStyle(page).fontFamily;
        await document.fonts.load(`500 74px ${font}`).catch(() => {});
        if (gone) return;
        const stage = createStage(surface, font, stay);
        const part = (id: string) => page.querySelector<HTMLElement>(`#${id}`)!;
        const [statement, features, integrate, team, close] = [
          "statement",
          "features",
          "integrate",
          "team",
          "close",
        ].map(part);
        let last = performance.now();
        let opened = false;
        let shown = -1;
        let wasHidden = false;

        const skip = () => stage.finishIntro();
        const move = (e: PointerEvent) => {
          if (!quiet) stage.point((e.clientX / innerWidth) * 2 - 1, (e.clientY / innerHeight) * 2 - 1);
        };
        addEventListener("resize", stage.resize);
        addEventListener("pointermove", move, { passive: true });
        addEventListener("pointerdown", skip);
        addEventListener("keydown", skip);
        addEventListener("wheel", skip, { passive: true });

        const tick = (time: number) => {
          raf = requestAnimationFrame(tick);
          const passed = (time - last) / 1000;
          const dt = Math.min(0.05, passed);
          last = time;
          stage.advance(Math.min(0.4, passed));
          if (!opened && stage.introDone()) {
            opened = true;
            reveal();
          }
          const y = scrollY;
          const vh = innerHeight;
          const narrow = innerWidth < 960;
          const travel = Math.max(1, features.offsetHeight - vh);
          const inside = clamp((y - features.offsetTop) / travel);
          const index = Math.min(FEATURES.length - 1, Math.floor(inside * FEATURES.length));
          if (!narrow && index !== shown) {
            shown = index;
            setActive(index);
          }

          const read = clamp((y - statement.offsetTop + vh * 0.2) / Math.max(1, statement.offsetHeight - vh));
          statement.style.setProperty("--lit", String(read * (WORDS.length + 1)));

          if (narrow) {
            wasHidden = true;
            return;
          }

          let goal: Pose;
          if (y < integrate.offsetTop + vh * 0.1) {
            const start = statement.offsetTop - vh * 0.1;
            const entering = smooth(clamp((y - start) / Math.max(1, features.offsetTop - start)));
            goal = mix(HERO, { ...APART, active: entering > 0.92 ? index : -1 }, entering);
          } else {
            const leaving = smooth(clamp((y - (close.offsetTop - vh)) / vh));
            goal = mix(BACK, CLOSE, leaving);
            team.style.setProperty("--fade", String(1 - clamp(leaving * 3)));
          }
          // Integrate, Pricing, and Technologies are solid, so nothing is drawn behind them.
          const hidden = y > integrate.offsetTop + 2 && y + vh < team.offsetTop - 2;
          if (hidden) {
            wasHidden = true;
            return;
          }
          stage.frame(goal, dt, wasHidden || quiet);
          wasHidden = false;
        };
        raf = requestAnimationFrame(tick);
        undo = () => {
          removeEventListener("resize", stage.resize);
          removeEventListener("pointermove", move);
          removeEventListener("pointerdown", skip);
          removeEventListener("keydown", skip);
          removeEventListener("wheel", skip);
          stage.dispose();
        };
      })
      .catch(() => {
        if (gone) return;
        setNoStage(true);
        reveal();
      });

    return () => {
      gone = true;
      clearTimeout(fallback);
      cancelAnimationFrame(raf);
      document.documentElement.classList.remove("layers-hold");
      undo();
    };
  }, []);

  const go = (index: number) => {
    setActive(index);
    const section = document.getElementById("features");
    if (!section || innerWidth < 960) return;
    const travel = section.offsetHeight - innerHeight;
    scrollTo({ top: section.offsetTop + (travel * (index + 0.5)) / FEATURES.length, behavior: "smooth" });
  };

  return (
    <div className="lx" ref={root} data-open={open} data-flat={noStage} data-scrolled={scrolled}>
      <noscript>
        <style>{".lx .lx-top,.lx .lx-hero-text{opacity:1!important;transform:none!important}"}</style>
      </noscript>
      <canvas ref={canvas} className="lx-canvas" aria-hidden="true" />
      <Image className="lx-mark" src="/brand/lockup.png" alt="" width={1680} height={320} priority />

      <header className="lx-top">
        <Link href="/" className="lx-brand" aria-label="Exhibit home">
          <Image src="/brand/lockup.png" alt="Exhibit" width={1680} height={320} priority />
        </Link>

        <nav className="lx-desktop-nav" aria-label="Main">
          {NAV_LINKS.map((link) => (
            <a key={link.href} href={link.href}>
              {link.label}
            </a>
          ))}
        </nav>

        <div className="lx-top-actions">
          <Link className="lx-top-button" href="/overview">
            <span>Open workspace</span>
            <ArrowRight size={14} aria-hidden="true" />
          </Link>
          <button
            type="button"
            className="lx-menu-btn"
            aria-label={menuOpen ? "Close menu" : "Open menu"}
            aria-expanded={menuOpen}
            aria-controls="lx-mobile-nav"
            onClick={() => setMenuOpen((prev) => !prev)}
          >
            {menuOpen ? <X size={20} aria-hidden="true" /> : <Menu size={20} aria-hidden="true" />}
          </button>
        </div>
      </header>

      {menuOpen && (
        <nav id="lx-mobile-nav" className="lx-mobile-nav" aria-label="Mobile navigation">
          {NAV_LINKS.map((link) => (
            <a key={link.href} href={link.href} onClick={() => setMenuOpen(false)}>
              {link.label}
            </a>
          ))}
          <Link href="/overview" className="lx-mobile-cta" onClick={() => setMenuOpen(false)}>
            <span>Open the workspace</span>
            <ArrowRight size={16} aria-hidden="true" />
          </Link>
        </nav>
      )}

      <main>
        <section className="lx-hero">
          <div className="lx-hero-text">
            <span className="lx-hero-pill">
              <span className="lx-dot" aria-hidden="true" />
              Evidence-backed incident investigation
            </span>
            <h1>See how it knows.</h1>
            <p>
              AI that investigates cloud failures, anchors every claim to telemetry evidence, and
              waits for your approval before anything changes.
            </p>
            <div className="lx-hero-ctas">
              <Link className="lx-button" href="/overview">
                <span>Open the workspace</span>
                <ArrowRight size={17} aria-hidden="true" />
              </Link>
              <a className="lx-button-ghost" href="#integrate">
                How to integrate
              </a>
            </div>
            <dl className="lx-hero-metrics">
              {HERO_METRICS.map((item) => (
                <div key={item.value}>
                  <dt>{item.value}</dt>
                  <dd>{item.label}</dd>
                </div>
              ))}
            </dl>
          </div>
        </section>

        <section id="statement" className="lx-say">
          <div>
            <p>
              {WORDS.map((word, i) => (
                <span key={i} style={{ "--i": i } as CSSProperties}>
                  {word}{" "}
                </span>
              ))}
            </p>
          </div>
        </section>

        <section id="features" className="lx-features" aria-label="Features">
          <div className="lx-pin">
            <div className="lx-panel">
              <figure>
                {FEATURES.map((feature, i) => (
                  <Image
                    key={feature.name}
                    data-on={i === active}
                    src={`/layers/${feature.image}.webp`}
                    alt={feature.alt}
                    fill
                    sizes="(max-width: 959px) 100vw, 42vw"
                    loading="eager"
                  />
                ))}
              </figure>
              <ol>
                {FEATURES.map((feature, i) => (
                  <li key={feature.name} data-on={i === active}>
                    <h2>
                      <button
                        type="button"
                        aria-current={i === active || undefined}
                        onClick={() => go(i)}
                      >
                        {feature.name}
                      </button>
                    </h2>
                    <div>
                      <p>{feature.text}</p>
                    </div>
                  </li>
                ))}
              </ol>
            </div>
          </div>
        </section>

        <IntegrationSection />

        <PricingSection />

        <section id="technologies" className="lx-tech">
          <div className="lx-tech-panel">
            <div className="lx-tech-image">
              <Image
                src="/layers/cluster.webp"
                alt="A field of graphite, copper and glass hexagons, like services in a cluster"
                fill
                sizes="100vw"
              />
            </div>
            <div className="lx-tech-body">
              <p className="lx-eyebrow lx-eyebrow-dark">Architecture stack</p>
              <h2>What it’s made of.</h2>
              <ul>
                {TECHNOLOGIES.map(([name, role]) => (
                  <li key={name}>
                    <strong>{name}</strong>
                    <span>{role}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </section>

        <section id="team" className="lx-team">
          <div className="lx-back">
            <h2>Team Telepath</h2>
            <ul>
              {TEAM.map(({ name, href }) => (
                <li key={name}>{href ? <a href={href}>{name}</a> : name}</li>
              ))}
            </ul>
          </div>
        </section>

        <section id="close" className="lx-close">
          <div>
            <h2>Look inside.</h2>
            <p className="lx-close-sub">
              Inspect a live case, check your telemetry compatibility, or start in Shadow Mode with
              zero production writes.
            </p>
            <div className="lx-hero-ctas">
              <Link className="lx-button" href="/overview">
                <span>Open the workspace</span>
                <ArrowRight size={17} aria-hidden="true" />
              </Link>
              <a className="lx-button-ghost" href="#pricing">
                Compare plans
              </a>
            </div>
          </div>
        </section>
      </main>

      <footer className="lx-footer">
        <div className="lx-wrap lx-footer-inner">
          <div className="lx-footer-brand">
            <Image src="/brand/lockup-dark.png" alt="Exhibit" width={1680} height={320} />
            <p>Every diagnosis comes with its evidence.</p>
          </div>
          <div className="lx-footer-cols">
            <div>
              <h3>Product</h3>
              <a href="#features">Features</a>
              <a href="#integrate">Integration guide</a>
              <a href="#pricing">Plans &amp; tiers</a>
              <a href="#technologies">Stack</a>
            </div>
            <div>
              <h3>Workspace</h3>
              <Link href="/overview">Overview</Link>
              <Link href="/incidents">Incidents</Link>
              <Link href="/fault-dna">Fault DNA</Link>
              <Link href="/integrations">Data sources</Link>
            </div>
          </div>
        </div>
        <div className="lx-wrap lx-footer-bottom">
          <span>Built in Bengaluru by Team Telepath</span>
          <span>MIT License</span>
        </div>
      </footer>
    </div>
  );
}
