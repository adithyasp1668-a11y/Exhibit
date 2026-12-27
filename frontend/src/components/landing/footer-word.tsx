"use client";

import type { CSSProperties, PointerEvent } from "react";

const LETTERS = [..."Exibit"].map((letter, i) => (
  <i key={i} style={{ "--i": i } as CSSProperties}>
    {letter}
  </i>
));

/** The name across the footer. It comes into focus as you scroll to it, and the cursor sharpens what it passes. */
export function FooterWord() {
  const focus = (event: PointerEvent<HTMLDivElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    event.currentTarget.style.setProperty("--mx", `${(event.clientX - box.left).toFixed(0)}px`);
    event.currentTarget.style.setProperty("--my", `${(event.clientY - box.top).toFixed(0)}px`);
  };
  return (
    <div className="lf-word" onPointerMove={focus} onPointerDown={focus} aria-hidden="true">
      <span className="lf-soft">{LETTERS}</span>
      <span className="lf-sharp">{LETTERS}</span>
      <span className="lf-lens">{LETTERS}</span>
    </div>
  );
}
