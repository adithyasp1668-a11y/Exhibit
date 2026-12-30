"use client";
import localFont from "next/font/local";
import { MotionConfig, motion, useMotionValue, useReducedMotion, useSpring } from "motion/react";
import { useEffect, useRef, type ReactNode } from "react";
import "./site.css";

const display = localFont({
  src: "../../../node_modules/@fontsource-variable/funnel-display/files/funnel-display-latin-wght-normal.woff2",
  weight: "300 800",
  variable: "--font-display",
});
const pen = localFont({
  src: "../../../node_modules/@fontsource/reenie-beanie/files/reenie-beanie-latin-400-normal.woff2",
  weight: "400",
  variable: "--font-pen",
});

export function Site({ children }: { children: ReactNode }) {
  return (
    <MotionConfig reducedMotion="user">
      <noscript>
        <style>{"[data-reveal]{opacity:1!important;transform:none!important}"}</style>
      </noscript>
      <div className={`site ${display.variable} ${pen.variable}`}>{children}</div>
    </MotionConfig>
  );
}

/** Rises into place once, when it scrolls into view. */
export function Reveal({ children, delay = 0, className }: { children: ReactNode; delay?: number; className?: string }) {
  return (
    <motion.div
      data-reveal
      className={className}
      initial={{ opacity: 0, y: 26 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "0px 0px -80px" }}
      transition={{ type: "spring", bounce: 0, visualDuration: 0.5, delay }}
    >
      {children}
    </motion.div>
  );
}

const ARROWS = {
  down: { box: "0 0 70 80", path: "M12 6C44 10 58 32 50 68", head: "M36 56L50 70L62 53" },
  left: { box: "0 0 90 60", path: "M84 10C66 44 38 50 10 38", head: "M26 26L9 38L25 52" },
  up: { box: "0 0 70 80", path: "M14 74C46 66 58 42 48 10", head: "M34 24L48 8L60 25" },
};

/** Handwriting with an arrow that draws itself. */
export function Note({ children, arrow, className = "" }: { children: ReactNode; arrow: keyof typeof ARROWS; className?: string }) {
  const { box, path, head } = ARROWS[arrow];
  const line = (delay: number) => ({
    initial: { pathLength: 0 },
    whileInView: { pathLength: 1 },
    viewport: { once: true },
    transition: { duration: 0.45, delay, ease: "easeOut" as const },
  });
  return (
    <p className={`note note-${arrow} ${className}`}>
      <span>{children}</span>
      <svg viewBox={box} fill="none" aria-hidden="true">
        <motion.path d={path} {...line(0.35)} />
        <motion.path d={head} {...line(0.75)} />
      </svg>
    </p>
  );
}

/** Exhibit's eye. The pupil looks towards the pointer. */
export function Eye({ className }: { className?: string }) {
  const box = useRef<SVGSVGElement>(null);
  const still = useReducedMotion();
  const x = useMotionValue(0);
  const y = useMotionValue(0);
  const spring = { stiffness: 160, damping: 20 };
  const dx = useSpring(x, spring);
  const dy = useSpring(y, spring);
  useEffect(() => {
    if (still) return;
    const look = (event: PointerEvent) => {
      const at = box.current?.getBoundingClientRect();
      if (!at) return;
      const ax = event.clientX - at.left - at.width / 2;
      const ay = event.clientY - at.top - at.height / 2;
      const far = Math.hypot(ax, ay) || 1;
      const reach = Math.min(1, far / 260);
      x.set((ax / far) * reach * 34);
      y.set((ay / far) * reach * 13);
    };
    window.addEventListener("pointermove", look, { passive: true });
    return () => window.removeEventListener("pointermove", look);
  }, [still, x, y]);
  return (
    <svg ref={box} className={className} viewBox="0 0 240 96" fill="none" aria-hidden="true">
      <path d="M12 52C44 12 106 2 164 14C194 20 216 34 228 46C198 84 134 94 76 82C46 76 24 64 12 52Z" fill="#f7ede1" />
      <motion.g style={{ x: dx, y: dy }}>
        <circle cx="122" cy="48" r="23" fill="#ff4a12" />
        <circle cx="122" cy="48" r="12" fill="#0f0a07" />
        <circle cx="130" cy="40" r="4.5" fill="#f7ede1" />
      </motion.g>
    </svg>
  );
}
