"use client";
import { api } from "@/lib/live/client";
import { stepLabel } from "@/lib/live/cases";
import type {
  EvidenceRecord,
  Step,
  TraceRecord,
} from "@/lib/live/types";
import { Problem } from "./bits";
import { Freshness } from "./freshness";
import { MetricChart } from "./metric-chart";
import { useLoad } from "./provider";

/** `service` marks the steps one service handled. */
export function TraceBars({
  record,
  service,
}: {
  record: TraceRecord;
  service?: string;
}) {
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
            data-picked={span.service === service || undefined}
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
      return (
        <>
          <p className="record-note">Usually {record.baseline}.</p>
          <MetricChart record={record} />
        </>
      );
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
    case "code":
      return (
        <>
          <p className="record-note">
            {record.repository} at commit {record.revision.slice(0, 7)}, the
            newest on its default branch. The deployed version may differ.
          </p>
          <ul className="record-lines">
            {record.snippets.map((part) => (
              <li key={part.url}>
                <small>
                  {part.path} · lines {part.start} to {part.end}
                </small>
                <pre className="command" tabIndex={0} aria-label={`Code from ${part.path}`}>
                  {part.code
                    .split("\n")
                    .map((line, index) => `${part.start + index}  ${line}`)
                    .join("\n")}
                </pre>
                {/^https:\/\/github\.com\//.test(part.url) && (
                  <a className="text-link" href={part.url} target="_blank" rel="noopener noreferrer">
                    Open these lines on GitHub
                  </a>
                )}
              </li>
            ))}
          </ul>
        </>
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
      {data && (
        <>
          <Freshness kind="history">
            Saved during the investigation. It doesn’t show the system now.
          </Freshness>
          <RecordBody record={data} />
        </>
      )}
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
