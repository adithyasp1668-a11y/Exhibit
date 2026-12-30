"use client";
import { AnimatePresence, motion, useReducedMotion, useScroll, useTransform } from "motion/react";
import { ArrowRight, Check, Minus, Plus, TriangleAlert, X } from "lucide-react";
import Image from "next/image";
import Link from "next/link";
import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { BUSINESSES, PLANS, QUESTIONS, STEP_WORDS, STEPS, TEAMS } from "./data";
import { ParticleEye } from "@/components/shared/particle-eye";
import { Footer } from "./footer";
import { Header } from "./header";
import { Note, Reveal, Site } from "./site";
import { TOOLS } from "./tools";

const SPRING = { type: "spring", bounce: 0, visualDuration: 0.45 } as const;

function Hero() {
  const shot = useRef<HTMLDivElement>(null);
  const still = useReducedMotion();
  const { scrollYProgress } = useScroll({ target: shot, offset: ["start end", "start 0.15"] });
  const rotateX = useTransform(scrollYProgress, [0, 1], [16, 0]);
  const scale = useTransform(scrollYProgress, [0, 1], [0.94, 1]);
  return (
    <section className="hero">
      <Image className="hero-photo" src="/site/servers.webp" alt="" fill priority sizes="100vw" />
      <div className="wrap hero-words">
        <ParticleEye className="hero-eye" dots={620} iris={false} lid="#ff8a55" accent="#ff5a1f" />
        <motion.h1 data-reveal initial={{ opacity: 0, y: 24 }} animate={{ opacity: 1, y: 0 }} transition={SPRING}>
          When your app breaks, know why.
        </motion.h1>
        <motion.p data-reveal initial={{ opacity: 0, y: 24 }} animate={{ opacity: 1, y: 0 }} transition={{ ...SPRING, delay: 0.08 }}>
          Exhibit finds what went wrong, shows you the proof and helps you fix it safely.
        </motion.p>
        <motion.div data-reveal className="row" initial={{ opacity: 0, y: 24 }} animate={{ opacity: 1, y: 0 }} transition={{ ...SPRING, delay: 0.16 }}>
          <Link href="/signup" className="btn">
            Sign up free <ArrowRight size={18} aria-hidden="true" />
          </Link>
          <a href="#how" className="btn ghost">
            See how it works
          </a>
        </motion.div>
      </div>
      <div className="wrap hero-stage" ref={shot}>
        <Note arrow="down" className="hero-note">
          the real dashboard, not a drawing
        </Note>
        <motion.div className="frame" style={still ? undefined : { rotateX, scale }}>
          <Image
            src="/site/incident.webp"
            alt="Exhibit’s dashboard showing a checkout problem that it found and fixed in the practice shop."
            width={1920}
            height={1200}
            priority
            sizes="(max-width: 1240px) 94vw, 1180px"
          />
        </motion.div>
      </div>
    </section>
  );
}

const ICONS = { done: Check, failed: X, unsure: TriangleAlert, waiting: Minus };

function Businesses() {
  const [active, setActive] = useState<string>(BUSINESSES[0].id);
  const item = BUSINESSES.find(({ id }) => id === active) ?? BUSINESSES[0];
  useEffect(() => {
    // Links such as /#bookings open that business.
    const read = () => {
      const id = window.location.hash.slice(1);
      if (BUSINESSES.some((other) => other.id === id)) setActive(id);
    };
    const first = window.setTimeout(read, 0);
    window.addEventListener("hashchange", read);
    // The router changes the address without a hashchange event.
    const click = (event: MouseEvent) => {
      const link = (event.target as Element).closest?.("a[href*='#']");
      const id = link?.getAttribute("href")?.split("#")[1];
      if (BUSINESSES.some((other) => other.id === id)) setActive(id as string);
    };
    document.addEventListener("click", click);
    return () => {
      window.clearTimeout(first);
      window.removeEventListener("hashchange", read);
      document.removeEventListener("click", click);
    };
  }, []);
  const move = (event: KeyboardEvent) => {
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key];
    if (!step) return;
    event.preventDefault();
    const at = BUSINESSES.findIndex(({ id }) => id === active);
    const next = BUSINESSES[(at + step + BUSINESSES.length) % BUSINESSES.length];
    setActive(next.id);
    document.getElementById(next.id)?.focus();
  };
  return (
    <section className="band" aria-labelledby="who-title">
      <div className="wrap">
        <Reveal className="head">
          <h2 id="who-title">Built for the way your business works</h2>
          <p>A failure looks different in a shop than in a booking app. Pick yours.</p>
        </Reveal>
        <div className="who">
          <div role="tablist" aria-label="Kinds of business" className="who-tabs" onKeyDown={move}>
            {BUSINESSES.map((other) => (
              <button
                key={other.id}
                id={other.id}
                type="button"
                role="tab"
                aria-selected={other.id === active}
                aria-controls="who-panel"
                tabIndex={other.id === active ? 0 : -1}
                onClick={() => setActive(other.id)}
              >
                {other.id === active && <motion.span layoutId="who-mark" className="who-mark" transition={SPRING} />}
                <strong>{other.name}</strong>
                <span>{other.line}</span>
              </button>
            ))}
          </div>
          <div id="who-panel" role="tabpanel" aria-labelledby={active} className="who-panel">
            <AnimatePresence mode="wait" initial={false}>
              <motion.div
                key={active}
                initial={{ opacity: 0, x: 24 }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0, x: -16 }}
                transition={{ duration: 0.22, ease: "easeOut" }}
              >
                <h3>{item.problem}</h3>
                <p>{item.help}</p>
                <ol className="chain">
                  {item.steps.map((step, index) => {
                    const Icon = ICONS[step.state];
                    return (
                      <motion.li
                        key={step.name}
                        data-state={step.state}
                        initial={{ opacity: 0, scale: 0.9 }}
                        animate={{ opacity: 1, scale: 1 }}
                        transition={{ ...SPRING, delay: 0.12 + index * 0.14 }}
                      >
                        <span className="chain-dot">
                          <Icon size={20} aria-hidden="true" />
                        </span>
                        <strong>{step.name}</strong>
                        <span>{STEP_WORDS[step.state]}</span>
                      </motion.li>
                    );
                  })}
                </ol>
                <p className="pen chain-note">{item.note}</p>
              </motion.div>
            </AnimatePresence>
          </div>
        </div>
        <dl className="teams">
          {TEAMS.map(({ name, gets }) => (
            <div key={name}>
              <dt>{name}</dt>
              <dd>{gets}</dd>
            </div>
          ))}
        </dl>
      </div>
    </section>
  );
}

function How() {
  const [active, setActive] = useState(0);
  return (
    <section className="band raised" id="how" aria-labelledby="how-title">
      <div className="wrap">
        <Reveal className="head">
          <h2 id="how-title">From “it’s broken” to “it’s fixed”</h2>
          <p>Four steps, all on one screen. You can follow every one of them.</p>
        </Reveal>
        <div className="how">
          <ol>
            {STEPS.map((step, index) => (
              <motion.li key={step.title} data-active={index === active} onViewportEnter={() => setActive(index)} viewport={{ margin: "-45% 0px -45% 0px" }}>
                <h3>{step.title}</h3>
                <p>{step.text}</p>
                <Image className="how-inline" src={step.image} alt={step.alt} width={1920} height={1200} sizes="94vw" />
              </motion.li>
            ))}
          </ol>
          <div className="how-stage" aria-hidden="true">
            {STEPS.map((step, index) => (
              <motion.div
                key={step.title}
                className="frame"
                initial={false}
                animate={{ opacity: index === active ? 1 : 0, y: index === active ? 0 : index < active ? -24 : 24 }}
                transition={SPRING}
              >
                <Image src={step.image} alt="" width={1920} height={1200} sizes="(max-width: 900px) 1px, 720px" />
              </motion.div>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}

function Result() {
  return (
    <section className="band flame" aria-labelledby="result-title">
      <div className="wrap result">
        <Reveal>
          <h2 id="result-title">We broke a shop’s checkout. Exhibit fixed it.</h2>
          <p>
            A wrong setting stopped every payment in our practice shop. Exhibit found it, tried the fix on a copy, deployed it and kept checking. Nobody touched a thing.
          </p>
        </Reveal>
        <dl>
          <div>
            <dt>Failed checkouts before</dt>
            <dd>100%</dd>
            <motion.span className="meter" initial={{ scaleX: 0 }} whileInView={{ scaleX: 1 }} viewport={{ once: true }} transition={{ duration: 0.7, ease: "easeOut" }} />
          </div>
          <div>
            <dt>Failed checkouts after</dt>
            <dd>0.5%</dd>
            <motion.span className="meter low" initial={{ scaleX: 0 }} whileInView={{ scaleX: 1 }} viewport={{ once: true }} transition={{ duration: 0.4, delay: 0.5, ease: "easeOut" }} />
          </div>
        </dl>
        <p className="pen result-note">9 out of 9 safety checks passed first</p>
        <p className="small-print">Measured in our practice shop on 29 December 2026, with simple built-in rules in place of an AI model. It is a test shop, not a real customer.</p>
      </div>
    </section>
  );
}

function Safety() {
  return (
    <section className="band" id="safety" aria-labelledby="safety-title">
      <div className="wrap safety">
        <Reveal className="safety-words">
          <h2 id="safety-title">You stay in charge</h2>
          <ul>
            <li>
              <strong>The AI can only look.</strong> It reads your records and suggests a cause. It can’t run anything.
            </li>
            <li>
              <strong>A person decides.</strong> On a real system, nothing changes until someone on your team approves it.
            </li>
            <li>
              <strong>Not sure means stop.</strong> If the proof is weak, Exhibit says so and hands the case to you.
            </li>
            <li>
              <strong>Everything is written down.</strong> You can always see who decided what, and when.
            </li>
          </ul>
        </Reveal>
        <div className="safety-shot">
          <Reveal className="frame">
            <Image
              src="/site/handover.webp"
              alt="A case that Exhibit handed to a person because one of four checks was not met."
              width={1920}
              height={1200}
              sizes="(max-width: 900px) 94vw, 680px"
            />
          </Reveal>
          <Note arrow="up" className="safety-note">
            one check failed, so it asked a person
          </Note>
        </div>
      </div>
      <div className="wrap tools">
        <h3>Works with tools you may already use</h3>
        <ul>
          {TOOLS.map(({ name, logo }) => (
            <li key={name}>
              <span className="tool-logo">
                <svg viewBox="0 0 24 24" fill={logo.color} aria-hidden="true">
                  <path d={logo.path} />
                </svg>
              </span>
              {name}
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

function Plans() {
  return (
    <section className="band raised" id="plans" aria-labelledby="plans-title">
      <div className="wrap">
        <Reveal className="head">
          <h2 id="plans-title">Start small and grow</h2>
          <p>Exhibit is in its pilot stage, so nobody pays yet. These are the planned prices for after the pilot, and they may change.</p>
        </Reveal>
        <div className="plans">
          {PLANS.map((plan) => (
            <article key={plan.id} data-plan={plan.id}>
              <h3>{plan.name}</h3>
              <p>{plan.who}</p>
              <p className="price">
                <strong>{plan.price}</strong> <span>{plan.priceNote}</span>
              </p>
              <ul>
                {plan.points.map((point) => (
                  <li key={point}>
                    <Check size={17} aria-hidden="true" /> {point}
                  </li>
                ))}
              </ul>
              <Link href={`/signup?plan=${plan.id}`} className={plan.id === "standard" ? "btn dark" : "btn ghost"}>
                {plan.action}
              </Link>
            </article>
          ))}
        </div>
      </div>
    </section>
  );
}

function Questions() {
  const [open, setOpen] = useState(0);
  return (
    <section className="band" id="questions" aria-labelledby="questions-title">
      <div className="wrap questions">
        <Reveal>
          <h2 id="questions-title">Good questions</h2>
          <p className="pen">ask us anything</p>
        </Reveal>
        <div>
          {QUESTIONS.map(({ q, a }, index) => (
            <div key={q} className="question">
              <h3>
                <button type="button" aria-expanded={open === index} aria-controls={`answer-${index}`} onClick={() => setOpen(open === index ? -1 : index)}>
                  {q}
                  <motion.span animate={{ rotate: open === index ? 45 : 0 }} transition={SPRING}>
                    <Plus size={22} aria-hidden="true" />
                  </motion.span>
                </button>
              </h3>
              <motion.div
                id={`answer-${index}`}
                className="answer"
                inert={open !== index}
                initial={false}
                animate={{ height: open === index ? "auto" : 0, opacity: open === index ? 1 : 0 }}
                transition={{ duration: 0.25, ease: "easeOut" }}
              >
                <p>{a}</p>
              </motion.div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

export function Home() {
  return (
    <Site>
      <Header />
      <main id="content">
        <Hero />
        <Businesses />
        <How />
        <Result />
        <Safety />
        <Plans />
        <Questions />
        <section className="band last">
          <div className="wrap">
            <Reveal>
              <h2>Be ready before the next one</h2>
              <p>Set it up on a quiet day. You’ll be glad on a bad one.</p>
              <div className="row">
                <Link href="/signup" className="btn">
                  Sign up free <ArrowRight size={18} aria-hidden="true" />
                </Link>
                <Link href="/login" className="btn ghost">
                  Log in
                </Link>
              </div>
            </Reveal>
          </div>
        </section>
      </main>
      <Footer />
    </Site>
  );
}
