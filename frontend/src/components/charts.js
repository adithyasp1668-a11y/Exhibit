"use client";

export function MetricChart({ exhibit }) {
  const series = exhibit?.series || [];
  if (!series.length) {
    return (
      <div className="skeuo-well rounded-md p-4 text-xs text-[#98a0ad] font-mono">
        No metric samples available.
      </div>
    );
  }

  const width = 460;
  const height = 180;
  const padL = 42;
  const padR = 16;
  const padT = 16;
  const padB = 28;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const values = series.map((d) => d.value);
  const maxVal = Math.max(...values, exhibit.threshold || 0, 1) * 1.12;
  const minVal = 0;

  const xFor = (i) =>
    padL + (series.length === 1 ? plotW / 2 : (i / (series.length - 1)) * plotW);
  const yFor = (v) =>
    padT + plotH - ((v - minVal) / (maxVal - minVal || 1)) * plotH;

  const polylinePoints = series
    .map((d, i) => `${xFor(i).toFixed(1)},${yFor(d.value).toFixed(1)}`)
    .join(" ");

  const firstAnomalyIdx = series.findIndex((d) => d.anomaly);
  const lastAnomalyIdx =
    series.length - 1 - [...series].reverse().findIndex((d) => d.anomaly);

  const hasAnomaly = firstAnomalyIdx !== -1;
  const anomalyX1 = hasAnomaly ? xFor(firstAnomalyIdx) - 6 : 0;
  const anomalyX2 = hasAnomaly ? xFor(lastAnomalyIdx) + 6 : 0;

  const thresholdY =
    typeof exhibit.threshold === "number" ? yFor(exhibit.threshold) : null;

  return (
    <div className="skeuo-well rounded-md p-3">
      <div className="flex items-center justify-between text-[11px] font-mono text-[#98a0ad] mb-2">
        <span>
          Baseline: <strong className="text-[#eceef2]">{exhibit.baseline}</strong>
        </span>
        <span>
          Peak: <strong className="text-[#f87171]">{exhibit.anomaly_peak}</strong>
        </span>
      </div>

      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="w-full h-auto block"
        role="img"
        aria-label={exhibit.title}
      >
        {/* Horizontal grid lines */}
        {[0, 0.25, 0.5, 0.75, 1].map((t) => {
          const y = padT + plotH * (1 - t);
          const val = Math.round(minVal + (maxVal - minVal) * t);
          return (
            <g key={t}>
              <line
                x1={padL}
                y1={y}
                x2={width - padR}
                y2={y}
                stroke="#232730"
                strokeWidth="1"
              />
              <text
                x={padL - 6}
                y={y + 3}
                textAnchor="end"
                fill="#7d8594"
                fontSize="9"
                fontFamily="monospace"
              >
                {val}
              </text>
            </g>
          );
        })}

        {/* Solid anomaly window highlight (no gradient) */}
        {hasAnomaly && (
          <rect
            x={Math.max(padL, anomalyX1)}
            y={padT}
            width={Math.max(8, Math.min(width - padR, anomalyX2) - Math.max(padL, anomalyX1))}
            height={plotH}
            fill="#ef4444"
            fillOpacity="0.14"
            stroke="#ef4444"
            strokeOpacity="0.35"
            strokeWidth="1"
          />
        )}

        {/* Threshold line */}
        {thresholdY !== null && thresholdY >= padT && thresholdY <= padT + plotH && (
          <g>
            <line
              x1={padL}
              y1={thresholdY}
              x2={width - padR}
              y2={thresholdY}
              stroke="#f59e0b"
              strokeWidth="1.25"
              strokeDasharray="4 3"
            />
            <text
              x={width - padR}
              y={thresholdY - 4}
              textAnchor="end"
              fill="#f59e0b"
              fontSize="9"
              fontFamily="monospace"
            >
              threshold ({exhibit.threshold}
              {exhibit.unit})
            </text>
          </g>
        )}

        {/* Series line */}
        <polyline
          fill="none"
          stroke="#3b82f6"
          strokeWidth="2.2"
          strokeLinejoin="round"
          strokeLinecap="round"
          points={polylinePoints}
        />

        {/* Data points */}
        {series.map((d, i) => (
          <g key={`${d.time}-${i}`}>
            <circle
              cx={xFor(i)}
              cy={yFor(d.value)}
              r={d.anomaly ? 4 : 3}
              fill={d.anomaly ? "#ef4444" : "#3b82f6"}
              stroke="#111317"
              strokeWidth="1.5"
            />
            {(i === 0 ||
              i === series.length - 1 ||
              (i % 3 === 0 && series.length - 1 - i >= 2)) && (
              <text
                x={xFor(i)}
                y={height - 8}
                textAnchor="middle"
                fill="#7d8594"
                fontSize="9"
                fontFamily="monospace"
              >
                {d.time}
              </text>
            )}
          </g>
        ))}
      </svg>
    </div>
  );
}

export function ComparisonBar({ label, exhibitVal, baselineVal, unit = "%", higherIsBetter = true }) {
  const max = Math.max(exhibitVal, baselineVal, 1);
  const exWidth = Math.round((exhibitVal / max) * 100);
  const baseWidth = Math.round((baselineVal / max) * 100);

  return (
    <div className="skeuo-panel-flat rounded-lg p-3.5">
      <div className="flex items-center justify-between text-xs mb-2.5">
        <span className="font-medium text-[#eceef2]">{label}</span>
        <span className="text-[11px] font-mono text-[#98a0ad]">
          {higherIsBetter ? "Higher is better" : "Lower is better"}
        </span>
      </div>

      <div className="space-y-2">
        <div>
          <div className="flex justify-between text-[11px] font-mono mb-1">
            <span className="text-[#60a5fa] font-semibold">Exhibit</span>
            <span className="text-[#eceef2]">
              {exhibitVal}
              {unit}
            </span>
          </div>
          <div className="skeuo-well h-3 rounded-sm overflow-hidden p-[2px]">
            <div
              className="h-full bg-[#2563eb] rounded-[1px]"
              style={{ width: `${exWidth}%` }}
            />
          </div>
        </div>

        <div>
          <div className="flex justify-between text-[11px] font-mono mb-1">
            <span className="text-[#98a0ad]">Baseline (raw logs)</span>
            <span className="text-[#cbd2dd]">
              {baselineVal}
              {unit}
            </span>
          </div>
          <div className="skeuo-well h-3 rounded-sm overflow-hidden p-[2px]">
            <div
              className="h-full bg-[#525866] rounded-[1px]"
              style={{ width: `${baseWidth}%` }}
            />
          </div>
        </div>
      </div>
    </div>
  );
}
