"use client";
import { useState } from "react";
import Link from "next/link";
import { api } from "@/lib/live/client";
import { alertTitle, requestsThrough, spansOf, when } from "@/lib/live/cases";
import { serviceRole } from "@/lib/live/services";
import type { Case, Edge, TraceRecord } from "@/lib/live/types";
import { Problem, Tag } from "./bits";
import { TraceBars } from "./evidence";
import { useLoad } from "./provider";

/** The backend keeps at most this many steps of one request (tools/jaeger.py). */
const MOST_SPANS = 15;

function Part({ record, service }: { record?: TraceRecord; service: string }) {
  const part = record && spansOf(record, service);
  if (!part)
    return <span>{record ? "Not in this request" : "No timing yet"}</span>;
  return (
    <>
      <span>
        {part.count} {part.count === 1 ? "step" : "steps"}, longest{" "}
        {Math.round(part.longest)} ms
      </span>
      <Tag tone={part.failed ? "bad" : "good"}>
        {part.failed ? `${part.failed} failed` : "No errors"}
      </Tag>
    </>
  );
}

function Neighbours({
  title,
  none,
  names,
  record,
  onSelect,
}: {
  title: string;
  none: string;
  names: string[];
  record?: TraceRecord;
  onSelect: (service: string) => void;
}) {
  return (
    <section>
      <h2>{title}</h2>
      {names.length ? (
        <ul className="plain-list">
          {names.map((name) => (
            <li key={name}>
              <button className="text-link" onClick={() => onSelect(name)}>
                {serviceRole(name).title}
              </button>
              <Part record={record} service={name} />
            </li>
          ))}
        </ul>
      ) : (
        <p className="quiet-note">{none}</p>
      )}
    </section>
  );
}

/** Who calls a service, what it calls, and its part in one saved request. */
export function ServiceInspector({
  service,
  edges,
  cases,
  onSelect,
}: {
  service: string;
  edges: Edge[];
  cases: Case[];
  onSelect: (service: string) => void;
}) {
  const requests = requestsThrough(cases, service);
  const [chosen, setChosen] = useState("");
  const request = requests.find(({ id }) => id === chosen) ?? requests[0];
  const { data, error, loading } = useLoad(request?.id ?? null, () =>
    api.evidence(request!.id),
  );
  const record = data?.type === "trace" ? data : undefined;
  const names = (pick: "caller" | "callee", other: "caller" | "callee") => [
    ...new Set(
      edges.filter((edge) => edge[other] === service).map((edge) => edge[pick]),
    ),
  ];
  const changes = cases.flatMap((item) =>
    item.tool_log
      .filter(
        (step) =>
          step.tool === "get_recent_changes" &&
          step.exhibits.length > 0 &&
          step.summary.includes(service),
      )
      .map((step) => ({ item, step })),
  );
  return (
    <>
      <div className="call-columns">
        <Neighbours
          title="Called by"
          none="No caller was seen."
          names={names("caller", "callee")}
          record={record}
          onSelect={onSelect}
        />
        <Neighbours
          title="Calls"
          none="It wasn’t seen calling anything."
          names={names("callee", "caller")}
          record={record}
          onSelect={onSelect}
        />
      </div>
      <section>
        <h2>One request, step by step</h2>
        {request ? (
          <>
            <div className="filter-row flush">
              <select
                aria-label="Choose a request"
                value={request.id}
                onChange={(event) => setChosen(event.target.value)}
              >
                {requests.map(({ id, item }) => (
                  <option key={id} value={id}>
                    {id}: {alertTitle(item.alert_name)}, {when(item.firing_time)}
                  </option>
                ))}
              </select>
              <Link
                className="text-link"
                href={`/incidents/${request.item.id}`}
              >
                Open its incident
              </Link>
              {record && record.spans.length >= MOST_SPANS && (
                <Tag tone="quiet">Partial: only the main steps were saved</Tag>
              )}
            </div>
            {loading && <p className="quiet-note">Loading…</p>}
            <Problem>{error}</Problem>
            {record && (
              <>
                <p className="quiet-note">
                  {serviceRole(service).title} in this request: <Part record={record} service={service} />
                </p>
                <TraceBars record={record} service={service} />
              </>
            )}
          </>
        ) : (
          <p className="quiet-note">
            No saved request went through this service. Timings appear after an
            investigation follows one.
          </p>
        )}
      </section>
      <section>
        <h2>Recent changes</h2>
        {changes.length ? (
          <ul className="plain-list">
            {changes.map(({ item, step }) => (
              <li key={`${item.id}${step.step}`}>
                <Link className="text-link" href={`/incidents/${item.id}`}>
                  {alertTitle(item.alert_name)}
                </Link>
                <span>{step.summary}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="quiet-note">No investigation found a change here.</p>
        )}
      </section>
    </>
  );
}
