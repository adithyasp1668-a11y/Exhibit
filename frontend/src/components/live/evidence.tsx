"use client";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "@/lib/live/client";
import { stepLabel } from "@/lib/live/cases";
import type {
  EvidenceRecord,
  MetricRecord,
  Step,
  TraceRecord,
} from "@/lib/live/types";
import { Problem } from "./bits";
import { useLoad } from "./provider";

function MetricChart({ record }: { record: MetricRecord }) {
  const values = record.series.map((point) => point.value);
  return (
    <>
      <p className="record-note">
        Usually {record.baseline}
        {record.anomaly_peak ? `, went up to ${record.anomaly_peak}` : ""}.
      </p>
      <div
        className="record-chart"
        role="img"
        aria-label={`${record.title}: usually ${record.baseline}, highest ${Math.max(...values)}${record.unit}, latest ${values.at(-1)}${record.unit}`}
      >
        <ResponsiveContainer width="100%" height="100%">
          <LineChart
            data={record.series.map((point, index) => ({ ...point, index }))}
            margin={{ top: 10, right: 14, left: 0, bottom: 0 }}
          >
            <CartesianGrid stroke="var(--border)" vertical={false} />
            <XAxis
              dataKey="index"
              tickFormatter={(index: number) => record.series[index]?.time}
              stroke="var(--muted-foreground)"
              fontSize={11}
              tickLine={false}
              minTickGap={36}
            />
            <YAxis
              stroke="var(--muted-foreground)"
              fontSize={11}
              tickLine={false}
              axisLine={false}
              width={52}
              unit={record.unit.trim()}
            />
            <Tooltip
              isAnimationActive={false}
              labelFormatter={(index) =>
                `${record.series[Number(index)]?.time} UTC`
              }
              formatter={(value) => [`${value}${record.unit}`, record.title]}
              contentStyle={{
                background: "var(--card)",
                border: "1px solid var(--border)",
                borderRadius: 6,
                fontSize: 12,
              }}
            />
            {record.threshold !== null && (
              <ReferenceLine
                y={record.threshold}
                stroke="var(--muted-foreground)"
                strokeDasharray="4 4"
                label={{
                  value: "Limit",
                  position: "insideTopLeft",
                  fontSize: 11,
                  fill: "var(--muted-foreground)",
                }}
              />
            )}
            <Line
              dataKey="value"
              stroke="var(--primary)"
              strokeWidth={2}
              dot={false}
              isAnimationActive={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </>
  );
}

function TraceBars({ record }: { record: TraceRecord }) {
  const total = record.total_duration_ms || 1;
  return (
    <>
      <p className="record-note">
        One request, {Math.round(total)} ms from start to finish. Each bar is
        the time one service took.
      </p>
      <ol className="trace-bars">
        {record.spans.map((span) => (
          <li
            key={span.span_id}
            data-bad={span.status !== "ok" || undefined}
          >
            <div>
              <strong>{span.service}</strong>
              <small>{span.operation.split("/").at(-1)}</small>
              <span>{Math.round(span.duration_ms)} ms</span>
            </div>
            <i
              aria-hidden="true"
              style={{
                marginLeft: `${Math.min(99, (span.start_ms / total) * 100)}%`,
                width: `${Math.max(0.6, Math.min(100, (span.duration_ms / total) * 100))}%`,
              }}
            />
            {span.note && <p>{span.note}</p>}
          </li>
        ))}
      </ol>
    </>
  );
}

function RecordBody({ record }: { record: EvidenceRecord }) {
  switch (record.type) {
    case "metric":
      return <MetricChart record={record} />;
    case "trace":
      return <TraceBars record={record} />;
    case "log":
      return (
        <ul className="record-lines">
          {record.lines.map((line, index) => (
            <li key={index}>
              <small>
                {line.level} · {line.timestamp} · {line.pod}
                {line.count > 1 ? ` · seen ${line.count} times` : ""}
              </small>
              <code>{line.message}</code>
            </li>
          ))}
        </ul>
      );
    case "event":
      return (
        <ul className="record-lines">
          {record.events.map((event, index) => (
            <li key={index}>
              <small>
                {event.reason} · {event.time} · {event.object}
              </small>
              <code>{event.message}</code>
            </li>
          ))}
        </ul>
      );
    case "change":
      return (
        <ul className="record-lines">
          {record.diff.map((change) => (
            <li key={change.key}>
              <small>
                {change.key} · {record.timestamp}
              </small>
              <code className="was">Before: {change.before ?? "not known"}</code>
              <code className="now">After: {change.after ?? "not known"}</code>
            </li>
          ))}
        </ul>
      );
  }
}

/** One piece of evidence, exactly as it was saved during the investigation. */
export function EvidenceCard({ id, step }: { id: string; step?: Step }) {
  const { data, error, loading, reload } = useLoad(id, () => api.evidence(id));
  return (
    <article className="record" id={`evidence-${id}`} tabIndex={-1}>
      <header>
        <h3>{data?.title ?? id}</h3>
        <span>{id}</span>
      </header>
      {step && (
        <p className="record-note">
          Step {step.step}: {stepLabel(step).toLowerCase()}.
        </p>
      )}
      {loading && (
        <p className="quiet-note" role="status">
          Loading…
        </p>
      )}
      {error && (
        <>
          <Problem>{error}</Problem>
          <button className="control" onClick={reload}>
            Try again
          </button>
        </>
      )}
      {data && <RecordBody record={data} />}
    </article>
  );
}

export function EvidenceChips({
  ids,
  onOpen,
}: {
  ids: string[];
  onOpen: (id: string) => void;
}) {
  if (!ids.length) return null;
  return (
    <span className="chips">
      {ids.map((id) => (
        <button key={id} onClick={() => onOpen(id)} title={`Open ${id}`}>
          {id}
        </button>
      ))}
    </span>
  );
}
