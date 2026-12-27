"use client";

import { useEffect, useRef, useState } from "react";
import {
  LOG_COLUMNS,
  LOG_LINES,
  LOG_ROWS,
  noteFor,
  REST_LINE,
} from "./hero-logs";
import { WRONG_NAME } from "./typo";
import { introSeen, subscribeToIntro } from "./intro-state";

type Point = { x: number; y: number }; // both 0 to 1, across the eye's box

/** The eye from the Exibit mark, traced from public/logo-mark.jpg (box 355,502 to 887,760). */
const EYE_PATH =
  "M357 700 C350 694 352 688 358 680 C405 605 560 500 700 502 C780 503 850 535 884 565 Q890 571 885 578 C800 700 670 760 540 760 C460 760 400 735 357 700 Z";

const PUPIL_REACH = 0.264; // pupil radius as a share of the eye's height, less a sliver of overlap

// The eye's upper and lower edge at a few points along its width.
const EDGES = [
  { x: 0.2, top: 0.33, bottom: 0.965 },
  { x: 0.26, top: 0.248, bottom: 0.99 },
  { x: 0.4, top: 0.11, bottom: 0.985 },
  { x: 0.55, top: 0.03, bottom: 0.94 },
  { x: 0.7, top: 0.005, bottom: 0.825 },
  { x: 0.84, top: 0.055, bottom: 0.62 },
];

const REST: Point = { x: 0.645, y: ((REST_LINE % LOG_ROWS) + 0.5) / LOG_ROWS };
const GLIDE_FROM: Point = { x: 0.2, y: 0.65 };
const GLIDE_MS = 2200;

const between = (value: number, low: number, high: number) =>
  Math.min(high, Math.max(low, value));

/** The nearest place the pupil can sit without leaving the eye. */
function insideEye({ x, y }: Point): Point {
  const cx = between(x, EDGES[0].x, EDGES[EDGES.length - 1].x);
  const next = Math.max(
    1,
    EDGES.findIndex((edge) => edge.x >= cx),
  );
  const a = EDGES[next - 1];
  const b = EDGES[next];
  const t = (cx - a.x) / (b.x - a.x);
  const top = a.top + (b.top - a.top) * t + PUPIL_REACH;
  const bottom = a.bottom + (b.bottom - a.bottom) * t - PUPIL_REACH;
  return {
    x: cx,
    y: top > bottom ? (top + bottom) / 2 : between(y, top, bottom),
  };
}

function lineAt({ x, y }: Point) {
  const column = Math.min(LOG_COLUMNS - 1, Math.floor(x * LOG_COLUMNS));
  return column * LOG_ROWS + Math.min(LOG_ROWS - 1, Math.floor(y * LOG_ROWS));
}

const COLUMNS = Array.from({ length: LOG_COLUMNS }, (_, i) =>
  LOG_LINES.slice(i * LOG_ROWS, (i + 1) * LOG_ROWS)
    .map((line) => line.join(" "))
    .join("\n"),
);

/** The mark's eye, filled with raw logs. The pupil makes the line beneath it readable. */
export function LogEye() {
  const eye = useRef<HTMLDivElement>(null);
  const [line, setLine] = useState(REST_LINE);

  useEffect(() => {
    const node = eye.current;
    if (!node) return;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)");

    let at = REST;
    let target = REST;
    let glideStart = 0;
    let frame = 0;
    let returnTimer = 0;

    const place = (point: Point) => {
      at = point;
      node.style.setProperty("--x", point.x.toFixed(4));
      node.style.setProperty("--y", point.y.toFixed(4));
      setLine(lineAt(point));
    };

    const step = (now: number) => {
      if (glideStart) {
        const t = between((now - glideStart) / GLIDE_MS, 0, 1);
        const eased = t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2;
        place({
          x: GLIDE_FROM.x + (REST.x - GLIDE_FROM.x) * eased,
          y: GLIDE_FROM.y + (REST.y - GLIDE_FROM.y) * eased,
        });
        if (t === 1) glideStart = 0;
      } else {
        const dx = target.x - at.x;
        const dy = target.y - at.y;
        if (Math.abs(dx) + Math.abs(dy) < 0.002) {
          place(target);
          frame = 0;
          return;
        }
        place({ x: at.x + dx * 0.18, y: at.y + dy * 0.18 });
      }
      frame = requestAnimationFrame(step);
    };
    const run = () => {
      if (!frame) frame = requestAnimationFrame(step);
    };
    const lookAt = (point: Point) => {
      glideStart = 0;
      target = point;
      if (still.matches) place(point);
      else run();
    };

    const follow = (event: PointerEvent) => {
      window.clearTimeout(returnTimer);
      const box = node.getBoundingClientRect();
      lookAt(
        insideEye({
          x: (event.clientX - box.left) / box.width,
          y: (event.clientY - box.top) / box.height,
        }),
      );
    };
    // A click makes it blink.
    const blink = () => {
      if (still.matches) return;
      node.querySelectorAll<HTMLElement>(".lp-lid i").forEach((lid, i) => {
        const open = `translateY(${i ? 108 : -108}%)`;
        lid.animate(
          [
            { transform: open },
            { transform: "none", offset: 0.42 },
            { transform: open },
          ],
          {
            duration: 300,
            easing: "ease-in-out",
          },
        );
      });
    };
    const leave = () => {
      window.clearTimeout(returnTimer);
      returnTimer = window.setTimeout(() => lookAt(REST), 900);
    };

    // One sweep across the logs, right after the intro lifts. Otherwise the eye is already at rest.
    let stopWaiting = () => {};
    if (!introSeen() && !still.matches) {
      place(GLIDE_FROM);
      stopWaiting = subscribeToIntro(() => {
        glideStart = performance.now() + 250;
        run();
      });
    }

    node.addEventListener("pointermove", follow);
    node.addEventListener("pointerdown", follow);
    node.addEventListener("click", blink);
    node.addEventListener("pointerleave", leave);
    node.addEventListener("pointercancel", leave);
    return () => {
      stopWaiting();
      cancelAnimationFrame(frame);
      window.clearTimeout(returnTimer);
      node.removeEventListener("pointermove", follow);
      node.removeEventListener("pointerdown", follow);
      node.removeEventListener("click", blink);
      node.removeEventListener("pointerleave", leave);
      node.removeEventListener("pointercancel", leave);
    };
  }, []);

  const [time, service, message] = LOG_LINES[line];
  const note = noteFor(LOG_LINES[line]);

  return (
    <>
      <svg width="0" height="0" className="lp-defs" aria-hidden="true">
        <clipPath id="lp-eye-shape" clipPathUnits="objectBoundingBox">
          <path
            d={EYE_PATH}
            transform="scale(0.0018797 0.0038760) translate(-355 -502)"
          />
        </clipPath>
      </svg>
      <div
        ref={eye}
        className="lp-eye"
        style={{ "--x": REST.x, "--y": REST.y } as React.CSSProperties}
        aria-hidden="true"
      >
        <div className="lp-eye-body">
          <svg className="lp-eye-rim" viewBox="355 502 532 258">
            {[7, 6, 5, 4, 3, 2, 1].map((level) => (
              <path
                key={level}
                d={EYE_PATH}
                transform={`translate(0 ${level * 1.5})`}
              />
            ))}
          </svg>
          <div className="lp-eye-ball">
            <div className="lp-wall">
              {COLUMNS.map((text, i) => (
                <pre key={i}>{text}</pre>
              ))}
            </div>
            <div
              className="lp-pupil"
              data-found={
                line === REST_LINE || message.includes(WRONG_NAME)
              }
              data-noted={note !== null}
            >
              <div className="lp-lens">
                <span className="lp-lens-from">
                  {time} {service}
                </span>
                <span className="lp-lens-line">{message}</span>
                {note && <span className="lp-lens-note">{note}</span>}
              </div>
            </div>
            <span className="lp-lid">
              <i />
            </span>
            <span className="lp-lid">
              <i />
            </span>
          </div>
        </div>
      </div>
    </>
  );
}
