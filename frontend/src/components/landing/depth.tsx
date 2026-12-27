"use client";

import { type PointerEvent, type ReactNode, useEffect, useRef } from "react";
import { X_PATH } from "./pixar-preloader";

const SOCKET = "M210 337 C248 264 395 214 460 276 C422 346 294 400 212 345 Q206 343 210 337 Z";

/** Leans towards the cursor. The angle is read by CSS from --rx and --ry. */
export function Tilt({ className, children }: { className?: string; children: ReactNode }) {
  const lean = (event: PointerEvent<HTMLDivElement>) => {
    if (event.pointerType !== "mouse") return;
    const box = event.currentTarget.getBoundingClientRect();
    const style = event.currentTarget.style;
    style.setProperty("--ry", `${(((event.clientX - box.left) / box.width - 0.5) * 7).toFixed(2)}deg`);
    style.setProperty("--rx", `${((0.5 - (event.clientY - box.top) / box.height) * 6).toFixed(2)}deg`);
  };
  return (
    <div
      className={`lp-tilt ${className ?? ""}`}
      onPointerMove={lean}
      onPointerLeave={(event) => {
        event.currentTarget.style.removeProperty("--ry");
        event.currentTarget.style.removeProperty("--rx");
      }}
    >
      {children}
    </div>
  );
}

/** Points --gx and --gy (-1 to 1) from the element to the cursor. */
function useGaze<T extends Element & ElementCSSInlineStyle>() {
  const ref = useRef<T>(null);
  useEffect(() => {
    const node = ref.current;
    if (!node || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let frame = 0;
    let seen = false;
    const watcher = new IntersectionObserver(([entry]) => {
      seen = entry.isIntersecting;
    });
    watcher.observe(node);
    const look = (event: globalThis.PointerEvent) => {
      if (!seen || frame) return;
      frame = requestAnimationFrame(() => {
        frame = 0;
        const box = node.getBoundingClientRect();
        const dx = event.clientX - (box.left + box.width / 2);
        const dy = event.clientY - (box.top + box.height / 2);
        const far = Math.hypot(dx, dy) || 1;
        const pull = Math.min(1, far / 160);
        node.style.setProperty("--gx", ((dx / far) * pull).toFixed(3));
        node.style.setProperty("--gy", ((dy / far) * pull).toFixed(3));
      });
    };
    window.addEventListener("pointermove", look);
    window.addEventListener("pointerdown", look);
    return () => {
      watcher.disconnect();
      cancelAnimationFrame(frame);
      window.removeEventListener("pointermove", look);
      window.removeEventListener("pointerdown", look);
    };
  }, []);
  return ref;
}

/** One of the intro's eyeballs. */
export function Eyeball() {
  const ref = useGaze<HTMLSpanElement>();
  return (
    <span className="lp-eyeball" ref={ref} aria-hidden="true">
      <i />
    </span>
  );
}

/** The mark from the intro, standing on the page and watching the cursor. */
export function WatchingMark() {
  const ref = useGaze<SVGSVGElement>();
  return (
    <svg ref={ref} viewBox="30 100 586 440" className="lp-mark" aria-hidden="true">
      <defs>
        <clipPath id="lp-mark-eye">
          <path d={SOCKET} />
        </clipPath>
        <linearGradient id="lp-mark-face" x1="12%" y1="4%" x2="88%" y2="96%">
          <stop offset="0%" stopColor="#3b3631" />
          <stop offset="55%" stopColor="#1f1d1b" />
          <stop offset="100%" stopColor="#141312" />
        </linearGradient>
      </defs>
      {[8, 7, 6, 5, 4, 3, 2, 1].map((level) => (
        <path key={level} d={X_PATH} fill={level > 6 ? "#5a1200" : "#7d1b00"} transform={`translate(0 ${level * 5})`} />
      ))}
      <path d={X_PATH} fill="url(#lp-mark-face)" stroke="#5a534a" strokeWidth="2.5" />
      <g clipPath="url(#lp-mark-eye)">
        <path d={SOCKET} fill="#f5efe3" />
        <g className="lp-mark-pupil">
          <circle cx="336" cy="306" r="44" fill="#171615" />
          <ellipse cx="320" cy="290" rx="9" ry="6" transform="rotate(-26 320 290)" fill="#fff" />
        </g>
        <rect className="lp-mark-lid" x="195" y="205" width="290" height="200" fill="#1f1d1b" />
      </g>
    </svg>
  );
}
