"use client";
import { useState } from "react";
import type { MetricRecord } from "@/lib/live/types";

const W = 640;
const H = 210;
const PAD = { top: 14, right: 12, bottom: 26, left: 56 };

/** A round number at or above the highest value, so the scale reads easily. */
function ceiling(value: number) {
  if (value <= 0) return 1;
  const size = 10 ** Math.floor(Math.log10(value));
  return [1, 1.5, 2, 3, 4, 5, 6, 8, 10].find((n) => n * size >= value)! * size;
}
const short = (value: number) =>
  Number(value.toPrecision(value >= 100 ? 4 : 3)).toLocaleString("en-GB");

/** One measurement over time, with its usual limit when there is one. */
export function MetricChart({ record }: { record: MetricRecord }) {
  const [at, setAt] = useState<number | null>(null);
  const points = record.series;
  const limit = record.threshold;
  if (!points.length) return <p className="quiet-note">No readings saved.</p>;
  const highest = Math.max(...points.map((point) => point.value));
  const top = ceiling(Math.max(highest, limit ?? 0));
  const x = (index: number) =>
    PAD.left +
    (index / Math.max(1, points.length - 1)) * (W - PAD.left - PAD.right);
  const y = (value: number) =>
    H - PAD.bottom - (value / top) * (H - PAD.top - PAD.bottom);
  const line = points
    .map((point, index) => `${index ? "L" : "M"}${x(index)} ${y(point.value)}`)
    .join("");
  const shown = at === null ? null : points[at];
  const ticks = [0, 1, 2, 3].map((n) =>
    Math.round((n / 3) * (points.length - 1)),
  );
  return (
    <figure className="metric-chart">
      <figcaption>
        {shown
          ? `${shown.time} UTC: ${short(shown.value)}${record.unit}`
          : `Highest ${short(highest)}${record.unit}, latest ${short(points.at(-1)!.value)}${record.unit}`}
      </figcaption>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        role="img"
        aria-label={`${record.title}: usually ${record.baseline}, highest ${short(highest)}${record.unit}, latest ${short(points.at(-1)!.value)}${record.unit}`}
        onPointerMove={(event) => {
          const box = event.currentTarget.getBoundingClientRect();
          const inside = ((event.clientX - box.left) / box.width) * W;
          const share = (inside - PAD.left) / (W - PAD.left - PAD.right);
          setAt(
            Math.round(Math.min(1, Math.max(0, share)) * (points.length - 1)),
          );
        }}
        onPointerLeave={() => setAt(null)}
      >
        {[0, top / 2, top].map((value) => (
          <g key={value}>
            <line
              className="grid"
              x1={PAD.left}
              x2={W - PAD.right}
              y1={y(value)}
              y2={y(value)}
            />
            <text x={PAD.left - 8} y={y(value) + 4} textAnchor="end">
              {short(value)}
              {record.unit.trim()}
            </text>
          </g>
        ))}
        {[...new Set(ticks)].map((index) => (
          <text
            key={index}
            x={x(index)}
            y={H - 7}
            textAnchor={
              index === 0
                ? "start"
                : index === points.length - 1
                  ? "end"
                  : "middle"
            }
          >
            {points[index].time}
          </text>
        ))}
        {limit !== null && limit !== undefined && (
          <>
            <line
              className="limit"
              x1={PAD.left}
              x2={W - PAD.right}
              y1={y(limit)}
              y2={y(limit)}
            />
            <text x={PAD.left + 6} y={y(limit) - 5}>
              Limit
            </text>
          </>
        )}
        <path className="line" d={line} />
        {shown && (
          <>
            <line
              className="cursor"
              x1={x(at!)}
              x2={x(at!)}
              y1={PAD.top}
              y2={H - PAD.bottom}
            />
            <circle cx={x(at!)} cy={y(shown.value)} r={5} />
          </>
        )}
      </svg>
    </figure>
  );
}
