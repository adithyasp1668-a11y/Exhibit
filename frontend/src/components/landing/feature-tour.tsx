"use client";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  Activity,
  GitCompare,
  ScanEye,
  ShieldCheck,
  Pause,
  Play,
} from "lucide-react";
import { CHECKOUT_FAILURES, PAYMENT_FAILURES } from "./case-data";
import { Tilt } from "./depth";
import { NAME_END, NAME_START, RIGHT_LETTERS, RIGHT_NAME, WRONG_LETTERS, WRONG_NAME } from "./typo";

const stages = [
  {
    icon: Activity,
    title: "Correlate telemetry",
    body: "Compare errors across services in the same time window. In this simulation, checkout failures reach 100% while payment errors stay below 1%.",
  },
  {
    icon: GitCompare,
    title: "Isolate the change",
    body: "Line up the first failed requests with deployment history. A checkout update swapped two letters in the name of the payment service.",
  },
  {
    icon: ScanEye,
    title: "Test the diagnosis",
    body: "Gemini proposes a cause. Check it against the configuration and service readings. A missing log alone can’t rule out a payment incident.",
  },
  {
    icon: ShieldCheck,
    title: "Control the repair",
    body: "Review the target and expected effect. A reviewer can block a proposed change. After a repair, check a fresh request before closing the incident.",
  },
];
function points(values: readonly number[]) {
  return values.map((n, i) => `${i * 24},${172 - n * 1.42}`).join(" ");
}
export function FeatureTour() {
  const [stage, setStage] = useState(0);
  const [paused, setPaused] = useState(false);
  const [visible, setVisible] = useState(false);
  const [picked, setPicked] = useState<number | null>(null);
  const [verdict, setVerdict] = useState<"approved" | "blocked" | null>(null);
  const root = useRef<HTMLElement>(null);
  const reading = picked ?? CHECKOUT_FAILURES.length - 1;
  const show = (next: number) => {
    setStage(next);
    setVerdict(null);
    setPaused(true);
  };
  const decide = (next: "approved" | "blocked" | null) => {
    setVerdict(next);
    setPaused(true);
  };
  useEffect(() => {
    const motion = matchMedia("(prefers-reduced-motion: reduce)");
    const observer = new IntersectionObserver(
      ([entry]) => setVisible(entry.isIntersecting),
      { threshold: 0.2 },
    );
    observer.observe(root.current!);
    const sync = () => setPaused(motion.matches);
    motion.addEventListener("change", sync);
    if (motion.matches) queueMicrotask(sync);
    return () => {
      observer.disconnect();
      motion.removeEventListener("change", sync);
    };
  }, []);
  useEffect(() => {
    if (!visible || paused) return;
    const timer = setInterval(
      () => setStage((i) => (i + 1) % stages.length),
      6500,
    );
    return () => clearInterval(timer);
  }, [visible, paused]);
  return (
    <section className="feature-tour" id="features" ref={root}>
      <div className="tour-heading">
        <div>
          <p className="story-label">Product features</p>
          <h2>Inside an investigation.</h2>
        </div>
        <button className="tour-play" onClick={() => setPaused(!paused)}>
          {paused ? <Play size={16} /> : <Pause size={16} />}{" "}
          {paused ? "Play tour" : "Pause tour"}
        </button>
      </div>
      <div className="tour-grid">
        <div>
          {stages.map(({ icon: Icon, title, body }, i) => (
            <button
              key={title}
              className="tour-item"
              aria-pressed={stage === i}
              onClick={() => show(i)}
            >
              <span>
                <Icon size={22} />
                {title}
              </span>
              {stage === i && <small>{body}</small>}
              {stage === i && visible && !paused && <i />}
            </button>
          ))}
        </div>
        <Tilt className="tour-screen">
          <header>
            <span>CHECKOUT</span>
            <span>Example case</span>
          </header>
          <div className="tour-visual" key={stage}>
            {stage === 0 && (
              <>
                <strong>Failed requests</strong>
                <svg
                  viewBox="0 0 480 204"
                  role="img"
                  aria-label="Checkout errors rise to 100 percent after the update. Payment errors remain under one percent."
                  onPointerMove={(event) => {
                    const box = event.currentTarget.getBoundingClientRect();
                    const last = CHECKOUT_FAILURES.length - 1;
                    setPaused(true);
                    setPicked(Math.max(0, Math.min(last, Math.round(((event.clientX - box.left) / box.width) * last))));
                  }}
                  onPointerLeave={() => setPicked(null)}
                >
                  {[30, 101, 172].map((y) => (
                    <path
                      key={y}
                      d={`M0 ${y}h480`}
                      stroke="#514f48"
                      strokeDasharray="3 5"
                    />
                  ))}
                  <path d="M264 10V178" stroke="#f5efe3" />
                  <text
                    x="255"
                    y="20"
                    textAnchor="end"
                    fill="#f5efe3"
                    fontSize="13"
                  >
                    16:44 UTC · rollout
                  </text>
                  {[CHECKOUT_FAILURES, PAYMENT_FAILURES].map((values, i) => (
                    <polyline
                      key={i}
                      points={points(values)}
                      fill="none"
                      pathLength="1"
                      stroke={i ? "#86cdc0" : "#ff5624"}
                      strokeWidth="4"
                    />
                  ))}
                  {picked !== null && (
                    <g className="tour-reading">
                      <path d={`M${picked * 24} 24V178`} />
                      <circle cx={picked * 24} cy={172 - CHECKOUT_FAILURES[picked] * 1.42} r="7" fill="#ff5624" />
                      <circle cx={picked * 24} cy={172 - PAYMENT_FAILURES[picked] * 1.42} r="5" fill="#86cdc0" />
                    </g>
                  )}
                </svg>
                <div className="tour-legend">
                  <span>Checkout · {CHECKOUT_FAILURES[reading]}%</span>
                  <span>Payment · {PAYMENT_FAILURES[reading]}%</span>
                </div>
              </>
            )}
            {stage === 1 && (
              <>
                <strong>Checkout deployment</strong>
                <code>PAYMENT_SERVICE_ADDR</code>
                <code className="old-port">− {RIGHT_NAME}</code>
                <code className="new-port">+ {WRONG_NAME}</code>
                <span className="tour-digits" aria-hidden="true">
                  {NAME_START}
                  <span>
                    <i>{RIGHT_LETTERS}</i>
                    <i>{WRONG_LETTERS}</i>
                  </span>
                  {NAME_END}
                </span>
                <p>No service has that name.</p>
              </>
            )}
            {stage === 2 && (
              <>
                <strong>Suspected cause</strong>
                <p>Checkout calls payments by a misspelled name.</p>
                <code>↗ Configuration changed at 16:44</code>
                <code>↗ Checkout failures follow the change</code>
                <code>？ No payment error logs retrieved</code>
                <a href="#answer">Inspect the original findings ↗</a>
              </>
            )}
            {stage === 3 && (
              <>
                <strong>Repair review</strong>
                <code>Target · checkoutservice</code>
                <p>
                  Restore the previous payment endpoint after checking the
                  deployment diff.
                </p>
                {verdict === null ? (
                  <div className="tour-verdict">
                    <button onClick={() => decide("approved")}>Approve</button>
                    <button onClick={() => decide("blocked")}>Block</button>
                  </div>
                ) : (
                  <div className="tour-verdict" data-verdict={verdict}>
                    <b>{verdict === "approved" ? "Approved" : "Blocked"}</b>
                    <button onClick={() => decide(null)}>Undo</button>
                  </div>
                )}
                <code role="status">
                  {verdict === null
                    ? "Human approval required"
                    : verdict === "approved"
                      ? "Next · repeat checkout to verify"
                      : "Nothing was changed"}
                </code>
                <Link href="/overview">Open workspace ↗</Link>
              </>
            )}
          </div>
        </Tilt>
      </div>
    </section>
  );
}
