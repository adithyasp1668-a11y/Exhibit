"use client";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { Expand, Minimize, Network, RotateCw } from "lucide-react";
import { LinkBadge, Problem, StateTag, Tag, Waiting } from "@/components/live/bits";
import { CaseMap, type Mark } from "@/components/live/case-map";
import { useLive, useLoad } from "@/components/live/provider";
import { ServiceInspector } from "@/components/live/service-inspector";
import { Blank, Heading } from "@/components/workspace/common";
import { alertTitle, caseState, serviceEdges, when } from "@/lib/live/cases";
import { api, request } from "@/lib/live/client";
import {
  calledBy,
  callersOf,
  dependents,
  serviceRole,
  serviceState,
} from "@/lib/live/services";
import type { Edge } from "@/lib/live/types";
import type { ServiceSummary } from "@/types/contracts";

const METRICS: [string, string][] = [
  ["error_rate", "Failed requests"],
  ["p95_latency", "Slowest responses"],
  ["request_rate", "Traffic"],
  ["memory", "Memory"],
  ["cpu", "Processor"],
  ["restarts", "Restarts"],
];

function ServiceReadings({ service }: { service: string }) {
  const { data, error, loading, reload } = useLoad(service, () =>
    api.health(service),
  );
  if (loading) return <p className="quiet-note">Taking readings…</p>;
  return (
    <>
      <Problem>{error}</Problem>
      {data && (
        <>
          <dl className="facts">
            {METRICS.filter(([name]) => data.metrics[name]).map(
              ([name, label]) => {
                const reading = data.metrics[name];
                const known =
                  reading.status === "ok" && typeof reading.value === "number";
                return (
                  <div key={name}>
                    <dt>{label}</dt>
                    <dd>
                      {known
                        ? `${Math.round(reading.value! * 100) / 100}${reading.unit ?? ""}`
                        : reading.status === "stale"
                          ? "Out of date"
                          : "No reading"}
                    </dd>
                  </div>
                );
              },
            )}
          </dl>
          <p className="quiet-note">
            {data.source}, {when(data.time)} UTC
          </p>
        </>
      )}
      <button className="control" onClick={reload}>
        <RotateCw size={14} /> Read again
      </button>
    </>
  );
}

const MARK: Partial<Record<Mark, string>> = {
  alert: "Raised an alert",
  cause: "Likely cause",
};
const titles = (names: string[]) =>
  names.map((name) => serviceRole(name).title).join(", ");

/** What one service is for, and how far a fault in it can reach. */
function About({ service, edges }: { service: string; edges: Edge[] }) {
  const { does } = serviceRole(service);
  const reach = dependents(edges, service);
  return (
    <section>
      <h2>What it does</h2>
      <p>{does ?? "Exhibit has no description of this service."}</p>
      <p className="quiet-note">
        {reach.length
          ? `If it fails, this can affect: ${titles(reach)}.`
          : "No other service was seen depending on it."}
      </p>
    </section>
  );
}

function Directory({
  names,
  edges,
  services,
  onSelect,
}: {
  names: string[];
  edges: Edge[];
  services: ServiceSummary[];
  onSelect: (service: string) => void;
}) {
  return (
    <section className="work-panel">
      <div className="panel-head">
        <h2>What each service does</h2>
      </div>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Service</th>
              <th>What it does</th>
              <th>Called by</th>
              <th>Calls</th>
              <th>State</th>
            </tr>
          </thead>
          <tbody>
            {names.map((name) => {
              const { title, does } = serviceRole(name);
              const state = serviceState(services, name);
              return (
                <tr key={name}>
                  <td>
                    <button className="text-link" onClick={() => onSelect(name)}>
                      {title}
                    </button>
                    {title !== name && <small className="tech-name">{name}</small>}
                  </td>
                  <td>{does ?? "No description"}</td>
                  <td>{titles(callersOf(edges, name)) || "None seen"}</td>
                  <td>{titles(calledBy(edges, name)) || "None seen"}</td>
                  <td>
                    <Tag tone={state.tone}>{state.label}</Tag>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export default function ServicesPage() {
  const { cases } = useLive();
  const recent = useLoad("checkout", () =>
    request<{
      items: ServiceSummary[];
      edges: Edge[];
      trace_count: number;
    }>("/api/v1/services"),
  );
  const refresh = recent.reload;
  useEffect(() => {
    const timer = setInterval(refresh, 30000);
    return () => clearInterval(timer);
  }, [refresh]);
  const map = useRef<HTMLElement>(null);
  const [full, setFull] = useState(false);
  const [error, setError] = useState("");
  const [picked, setPicked] = useState("");
  // Cases refresh often. Only redraw when a connection or a mark changes.
  const signature = JSON.stringify([
    recent.data?.edges ?? serviceEdges(cases ?? []),
    (cases ?? [])
      .filter((item) => caseState(item).open)
      .map((item) => [item.service, item.causes[0]?.service ?? ""]),
  ]);
  const { edges, marks } = useMemo(() => {
    const [found, open] = JSON.parse(signature) as [
      ReturnType<typeof serviceEdges>,
      [string, string][],
    ];
    const marked: Record<string, Mark> = {};
    for (const [service] of open) marked[service] = "alert";
    for (const [, cause] of open) if (cause) marked[cause] = "cause";
    return { edges: found, marks: marked };
  }, [signature]);
  const names = [
    ...new Set([
      ...edges.flatMap((edge) => [edge.caller, edge.callee]),
      ...(cases ?? []).map((item) => item.service),
    ]),
  ].sort();
  const known = recent.data?.items ?? recent.last?.items;
  const services = useMemo(() => known ?? [], [known]);
  const describe = useCallback(
    (name: string) => {
      const { title, does } = serviceRole(name);
      const mark = marks[name];
      return (
        <>
          <strong>{title}</strong>
          {title !== name && <code>{name}</code>}
          {does && <span>{does}</span>}
          <em>
            {[mark && MARK[mark], serviceState(services, name).label]
              .filter(Boolean)
              .join(" · ")}
          </em>
        </>
      );
    },
    [marks, services],
  );
  const choose = (name: string) => {
    setPicked(name);
    // The details open below the map, out of sight on most screens.
    requestAnimationFrame(() =>
      document
        .getElementById("service-details")
        ?.scrollIntoView({ block: "nearest" }),
    );
  };
  const related = (cases ?? []).filter(
    (item) =>
      item.service === picked ||
      item.causes.some((cause) => cause.service === picked),
  );

  useEffect(() => {
    const sync = () => setFull(document.fullscreenElement === map.current);
    document.addEventListener("fullscreenchange", sync);
    return () => document.removeEventListener("fullscreenchange", sync);
  }, []);
  async function toggle() {
    try {
      if (full) await document.exitFullscreen();
      else await map.current?.requestFullscreen();
      setError("");
    } catch {
      setError("This browser can’t show the map full screen.");
    }
  }
  return (
    <>
      <Heading
        title="Service map"
        description="Each box is one part of the app and says what it does. An arrow points from a service to one it needs, so trouble usually travels against the arrows."
      />
      <section className="work-panel map-panel" ref={map}>
        <div className="panel-head">
          <h2>Services</h2>
          <span className="quiet-note">
            {recent.data ? `Jaeger · ${recent.data.trace_count} recent checkout traces` :
              recent.error ? "Jaeger unavailable · saved case connections only" : "Checking recent traces…"}
          </span>
          {recent.error && <Tag tone="act">Partial map</Tag>}
          <LinkBadge />
          <button className="control" onClick={toggle}>
            {full ? <Minimize size={15} /> : <Expand size={15} />}{" "}
            {full ? "Exit full screen" : "Full screen"}
          </button>
        </div>
        {names.length ? (
          <>
            <div className="filter-row">
              <select
                aria-label="Choose a service"
                value={picked}
                onChange={(event) => setPicked(event.target.value)}
              >
                <option value="">Choose a service</option>
                {names.map((name) => (
                  <option key={name} value={name}>
                    {serviceRole(name).title === name
                      ? name
                      : `${serviceRole(name).title} (${name})`}
                  </option>
                ))}
              </select>
              <p className="map-key">
                <span className="map-alert">Raised an alert</span>
                <span className="map-cause">Likely cause</span>
                {names.length} services, {edges.length} connections. Choose a
                box to see only its connections.
              </p>
            </div>
            <Problem>{error}</Problem>
            {edges.length ? (
              <CaseMap
                edges={edges}
                marks={marks}
                describe={describe}
                picked={picked}
                onSelect={choose}
              />
            ) : (
              <Blank icon={Network} title="No map yet">
                Run an investigation. The map is drawn from the calls it sees.
              </Blank>
            )}
          </>
        ) : (
          <Waiting title="No services yet">
            Services appear here after the first investigation.
          </Waiting>
        )}
      </section>
      {picked && (
        <section className="work-panel" id="service-details">
          <div className="panel-head">
            <h2>{serviceRole(picked).title}</h2>
            <code className="tech-name">{picked}</code>
            <button className="control" onClick={() => setPicked("")}>
              Show all services
            </button>
          </div>
          <div className="case-body">
            <About service={picked} edges={edges} />
            <ServiceReadings service={picked} />
            <ServiceInspector
              key={picked}
              service={picked}
              edges={edges}
              cases={cases ?? []}
              onSelect={setPicked}
            />
            {related.length > 0 && (
              <section>
              <h2>Incidents</h2>
              <ul className="plain-list">
                {related.map((item) => (
                  <li key={item.id}>
                    <Link className="text-link" href={`/incidents/${item.id}`}>
                      {alertTitle(item.alert_name)}
                    </Link>
                    <StateTag item={item} />
                  </li>
                ))}
              </ul>
              </section>
            )}
          </div>
        </section>
      )}
      {names.length > 0 && (
        <Directory
          names={names}
          edges={edges}
          services={services}
          onSelect={choose}
        />
      )}
    </>
  );
}
