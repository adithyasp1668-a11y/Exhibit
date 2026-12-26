"use client";

import { Check, CreditCard, type LucideIcon, Mail, Search, ShoppingBag, ShoppingCart, Store, Truck, User, X } from "lucide-react";
import { type CSSProperties, useEffect, useRef, useState } from "react";

// An illustration of the checkout outage used in the example below it on the page.

type Mood = "ok" | "hurt" | "cause" | "idle";
type Service = {
  name: string;
  icon: LucideIcon;
  wide: [x: number, y: number]; // centre: percent across, pixels down
  tall: [x: number, y: number];
  steps: [mood: Mood, note: string][]; // one per step
};

const SERVICES: Service[] = [
  {
    name: "Shopper", icon: User, wide: [8, 168], tall: [23.5, 38],
    steps: [["ok", "places an order"], ["hurt", "can’t pay"], ["hurt", "can’t pay"], ["ok", "order placed"]],
  },
  {
    name: "Storefront", icon: Store, wide: [29, 168], tall: [23.5, 148],
    steps: [["ok", "shows the shop"], ["hurt", "shows an error"], ["hurt", "only a symptom"], ["ok", "shows the shop"]],
  },
  {
    name: "Checkout", icon: ShoppingCart, wide: [50, 168], tall: [23.5, 258],
    steps: [["ok", "runs the sale"], ["hurt", "just updated"], ["cause", "wrong address"], ["ok", "update undone"]],
  },
  {
    name: "Basket", icon: ShoppingBag, wide: [71, 48], tall: [76.5, 258],
    steps: [["ok", "holds the items"], ["ok", "working fine"], ["ok", "working fine"], ["ok", "holds the items"]],
  },
  {
    name: "Delivery", icon: Truck, wide: [71, 168], tall: [76.5, 368],
    steps: [["ok", "books a courier"], ["idle", "never asked"], ["idle", "never asked"], ["ok", "courier booked"]],
  },
  {
    name: "Payments", icon: CreditCard, wide: [71, 288], tall: [23.5, 368],
    steps: [["ok", "takes payment"], ["idle", "hears nothing"], ["ok", "working fine"], ["ok", "card charged"]],
  },
  {
    name: "Receipt", icon: Mail, wide: [92, 168], tall: [23.5, 478],
    steps: [["ok", "sent by email"], ["idle", "never sent"], ["idle", "never sent"], ["ok", "sent by email"]],
  },
];

type Link = { wide: string; tall: string; outage: "ok" | "broken" | "idle" };

const LINKS: Link[] = [
  { wide: "M16 168H21", tall: "M23.5 76V110", outage: "ok" },
  { wide: "M37 168H42", tall: "M23.5 186V220", outage: "ok" },
  { wide: "M58 168C60.5 168 60.5 48 63 48", tall: "M47 258H53", outage: "ok" },
  { wide: "M58 168H63", tall: "M47 272C50 272 50 368 53 368", outage: "idle" },
  { wide: "M79 168H84", tall: "M76.5 406C76.5 460 72 478 47 478", outage: "idle" },
  { wide: "M79 288C81.5 288 81.5 168 84 168", tall: "M23.5 406V440", outage: "idle" },
  { wide: "M58 168C60.5 168 60.5 288 63 288", tall: "M23.5 296V330", outage: "broken" }, // checkout to payments
];

const PROBES = ["M29 207V400", "M50 207V400", "M71 327V400"];

const STEPS = [
  { title: "A normal day", text: "Each service does its part, and the order goes through.", exibit: "Standing by" },
  {
    title: "One update goes wrong",
    text: "Checkout can’t reach Payments, so nothing after it happens either.",
    exibit: "An alert comes in: customers can’t check out",
  },
  {
    title: "Exibit finds the cause",
    text: "The error shows up in the storefront. Exibit traces it back to Checkout.",
    exibit: "The last update gave Checkout the wrong address for Payments",
  },
  {
    title: "You approve the fix",
    text: "The update is undone, and orders go through again.",
    exibit: "Update undone. Checkout is healthy again",
  },
];

const LAST = STEPS.length - 1;
const STEP_MS = 3600;

export function ServiceMap() {
  const root = useRef<HTMLDivElement>(null);
  const [step, setStep] = useState(0);
  const [playing, setPlaying] = useState(false);

  // Plays through once, the first time it is well in view.
  useEffect(() => {
    const node = root.current;
    if (!node || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const watcher = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting) return;
        watcher.disconnect();
        setPlaying(true);
      },
      { threshold: 0.45 },
    );
    watcher.observe(node);
    return () => watcher.disconnect();
  }, []);

  useEffect(() => {
    if (!playing || step === LAST) return;
    const timer = window.setTimeout(() => setStep(step + 1), STEP_MS);
    return () => window.clearTimeout(timer);
  }, [playing, step]);

  const outage = step === 1 || step === 2;
  const lines = (shape: "wide" | "tall") =>
    LINKS.map((link) => {
      const state = outage ? link.outage : "ok";
      return (
        <g key={link.wide} data-state={state}>
          <path d={link[shape]} className="lp-line" />
          {state === "ok" && <path d={link[shape]} className="lp-traffic" />}
        </g>
      );
    });

  return (
    <div className="lp-map" ref={root} data-step={step}>
      <div className="lp-map-canvas">
        <svg viewBox="0 0 100 490" preserveAspectRatio="none" className="lp-map-wide" aria-hidden="true">
          {lines("wide")}
          {PROBES.map((d) => (
            <path key={d} d={d} className="lp-probe" />
          ))}
        </svg>
        <svg viewBox="0 0 100 516" preserveAspectRatio="none" className="lp-map-tall" aria-hidden="true">
          {lines("tall")}
        </svg>

        <ul>
          {SERVICES.map(({ name, icon: Icon, wide, tall, steps }) => {
            const [mood, note] = steps[step];
            return (
              <li
                key={name}
                className="lp-node"
                data-mood={mood}
                style={{ "--x": wide[0], "--y": wide[1], "--tx": tall[0], "--ty": tall[1] } as CSSProperties}
              >
                <Icon aria-hidden="true" />
                <div>
                  <strong>{name}</strong>
                  <span>{note}</span>
                </div>
              </li>
            );
          })}
        </ul>

        <span className="lp-break" hidden={!outage} aria-hidden="true">
          <X />
        </span>

        <div className="lp-exibit" data-awake={step > 0} aria-live={playing && step < LAST ? "off" : "polite"}>
          {step === LAST ? <Check aria-hidden="true" /> : <Search aria-hidden="true" />}
          <div>
            <strong>Exibit</strong>
            <span>{STEPS[step].exibit}</span>
          </div>
          {step === 2 && <em>Waiting for your OK</em>}
        </div>
      </div>

      <ol className="lp-steps">
        {STEPS.map((item, i) => (
          <li key={item.title}>
            <button
              type="button"
              aria-current={i === step ? "step" : undefined}
              onClick={() => {
                setPlaying(false);
                setStep(i);
              }}
            >
              <strong>{item.title}</strong>
              <span>{item.text}</span>
            </button>
          </li>
        ))}
      </ol>
    </div>
  );
}
