"use client";

import Image from "next/image";
import { useEffect, useState } from "react";

const PRELOADER_SEEN_KEY = "exhibit.saas-preloader.v3";
const STAGES = [
  "01 · Indexing telemetry",
  "02 · Linking citations",
  "03 · Verifying limits",
] as const;

export function Preloader() {
  const [phase, setPhase] = useState<"idle" | "active" | "leaving" | "done">("idle");
  const [stageIndex, setStageIndex] = useState(0);

  useEffect(() => {
    const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let alreadySeen = false;
    try {
      alreadySeen = sessionStorage.getItem(PRELOADER_SEEN_KEY) === "1";
    } catch {}

    if (prefersReduced || alreadySeen) {
      const doneTimer = window.setTimeout(() => setPhase("done"), 0);
      return () => window.clearTimeout(doneTimer);
    }

    const startTimer = window.setTimeout(() => setPhase("active"), 0);
    const t1 = window.setTimeout(() => setStageIndex(1), 400);
    const t2 = window.setTimeout(() => setStageIndex(2), 780);
    const tLeave = window.setTimeout(() => {
      setPhase("leaving");
      try {
        sessionStorage.setItem(PRELOADER_SEEN_KEY, "1");
      } catch {}
    }, 1180);
    const tDone = window.setTimeout(() => setPhase("done"), 1660);

    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setPhase("leaving");
        try {
          sessionStorage.setItem(PRELOADER_SEEN_KEY, "1");
        } catch {}
        window.setTimeout(() => setPhase("done"), 420);
      }
    };
    window.addEventListener("keydown", onKey);

    return () => {
      window.clearTimeout(startTimer);
      window.clearTimeout(t1);
      window.clearTimeout(t2);
      window.clearTimeout(tLeave);
      window.clearTimeout(tDone);
      window.removeEventListener("keydown", onKey);
    };
  }, []);

  if (phase === "done") return null;

  const dismiss = () => {
    setPhase("leaving");
    try {
      sessionStorage.setItem(PRELOADER_SEEN_KEY, "1");
    } catch {}
    window.setTimeout(() => setPhase("done"), 420);
  };

  return (
    <div
      className="ex-preloader"
      data-phase={phase}
      role="status"
      aria-live="polite"
      aria-label="Loading Exhibit"
      onClick={dismiss}
    >
      <div className="ex-preloader-lid ex-preloader-lid-top" aria-hidden="true" />
      <div className="ex-preloader-lid ex-preloader-lid-bottom" aria-hidden="true" />

      <div className="ex-preloader-core">
        <div className="ex-preloader-eye" aria-hidden="true">
          <svg viewBox="0 0 240 96" fill="none">
            <path
              className="ex-preloader-aperture"
              d="M12 52C44 12 106 2 164 14C194 20 216 34 228 46C198 84 134 94 76 82C46 76 24 64 12 52Z"
              fill="#F5EFE3"
              stroke="#FF3B00"
              strokeWidth="4.5"
            />
            <circle className="ex-preloader-pupil" cx="138" cy="46" r="19" fill="#161311" />
            <circle cx="145" cy="40" r="4" fill="#F5EFE3" opacity="0.9" />
          </svg>
        </div>
        <div className="ex-preloader-logo">
          <Image src="/brand/lockup-dark.png" alt="Exhibit" width={1680} height={320} priority />
        </div>
        <div className="ex-preloader-track" aria-hidden="true">
          <span className="ex-preloader-bar" />
        </div>
        <p className="ex-preloader-stage">{STAGES[stageIndex]}</p>
      </div>

      <button
        type="button"
        className="ex-preloader-skip"
        onClick={(event) => {
          event.stopPropagation();
          dismiss();
        }}
      >
        Skip · Esc
      </button>
    </div>
  );
}
