"use client";

import { useState } from "react";

const WIDTH = 480;
const HEIGHT = 200;
const FIRST_SAMPLE_S = 16 * 3600 + 38 * 60 + 28; // 16:38:28 UTC, then one every 30 seconds

const clock = (index: number) => {
  const s = FIRST_SAMPLE_S + index * 30;
  return [Math.floor(s / 3600), Math.floor(s / 60) % 60].map((n) => String(n).padStart(2, "0")).join(":");
};

export function ErrorChart({ values, what, label }: { values: readonly number[]; what: string; label: string }) {
  const [picked, setPicked] = useState<number | null>(null);
  const x = (i: number) => (i / (values.length - 1)) * WIDTH;
  const y = (v: number) => HEIGHT - (v / 100) * HEIGHT;
  const shown = picked ?? values.length - 1;

  return (
    <figure className="lp-chart">
      <p className="lp-chart-reading">
        <strong>{values[shown]}%</strong> of {what} failing at {clock(shown)}
      </p>
      <div className="lp-chart-plot">
        <div className="lp-chart-scale" aria-hidden="true">
          <span>100%</span>
          <span>50%</span>
          <span>0%</span>
        </div>
        <svg
          viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
          preserveAspectRatio="none"
          role="img"
          aria-label={label}
          onPointerMove={(event) => {
            const box = event.currentTarget.getBoundingClientRect();
            const share = (event.clientX - box.left) / box.width;
            setPicked(Math.min(values.length - 1, Math.max(0, Math.round(share * (values.length - 1)))));
          }}
          onPointerLeave={() => setPicked(null)}
        >
          {[0, 50, 100].map((v) => (
            <line key={v} x1="0" x2={WIDTH} y1={y(v)} y2={y(v)} className="lp-chart-grid" />
          ))}
          {picked !== null && <line x1={x(picked)} x2={x(picked)} y1="0" y2={HEIGHT} className="lp-chart-cursor" />}
          <polyline points={values.map((v, i) => `${x(i)},${y(v)}`).join(" ")} className="lp-chart-line" />
        </svg>
        <div className="lp-chart-times" aria-hidden="true">
          <span>{clock(0)}</span>
          <span>{clock(values.length - 1)}</span>
        </div>
      </div>
    </figure>
  );
}
