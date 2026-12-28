"use client";
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { Expand, Minimize, RotateCw } from "lucide-react";
import { LinkBadge, Problem, StateTag, Tag, Waiting } from "@/components/live/bits";
import { CaseMap, type Mark } from "@/components/live/case-map";
import { useLive, useLoad, useSignIn } from "@/components/live/provider";
import { ServiceMapImport } from "@/components/live/service-map-import";
import { ServiceInspector } from "@/components/live/service-inspector";
import { Heading } from "@/components/workspace/common";
import { alertTitle, caseState, serviceEdges, when } from "@/lib/live/cases";
import { api, request } from "@/lib/live/client";
import {
  calledBy,
  callersOf,
  dependents,
  serviceRole,
  serviceState,
} from "@/lib/live/services";
import { mapEdges, type MapEdge, type ServiceManifest } from "@/lib/live/service-map";
import { commitLink } from "@/lib/live/git-review";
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
function role(name: string, manifest?: ServiceManifest) {
  const defined = manifest?.services.find((item) => item.id === name);
  if (defined) return { title: defined.label, does: `${defined.kind} · ${defined.provider}` };
  return manifest || process.env.NEXT_PUBLIC_EXHIBIT_V2 === "1" ? { title: name, does: null } : serviceRole(name);
}

const titles = (names: string[], manifest?: ServiceManifest) =>
  names.map((name) => role(name, manifest).title).join(", ");

/** What one service is for, and how far a fault in it can reach. */
function About({ service, edges }: { service: string; edges: MapEdge[] }) {
  const { manifest } = useLive();
  const { does } = role(service, manifest);
  const source = manifest?.services.find((item) => item.id === service);
  const commit = source?.repository && source.revision && commitLink(source.repository, source.revision);
  const reach = dependents(edges, service);
  return (
    <section>
      <h2>What it does</h2>
      <p>{does ?? "Exhibit has no description of this service."}</p>
      {commit && <a className="text-link" href={commit} target="_blank" rel="noopener noreferrer">
        {manifest?.github ? "Scanned commit" : "Declared commit"} · {source?.repository} · {source?.revision}
      </a>}
      {manifest && <ul className="plain-list">
        {edges.filter((edge) => edge.caller === service || edge.callee === service).map((edge) => (
          <li key={JSON.stringify([edge.caller, edge.callee])}>
            <span>{titles([edge.caller], manifest)} → {titles([edge.callee], manifest)}</span>
            <span>{edge.origin === "both" ? "Declared and observed"
              : edge.origin === "declared" ? "Declared only" : "Observed only"}</span>
          </li>
        ))}
      </ul>}
      <p className="quiet-note">
        {reach.length
          ? `If it fails, this can affect: ${titles(reach, manifest)}.`
          : "No incoming dependencies are recorded."}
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
  const { manifest } = useLive();
  return (
    <section className="work-panel">
      <div className="panel-head">
        <h2>Service directory</h2>
      </div>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Service</th>
              <th>{manifest ? "Type and provider" : "What it does"}</th>
              <th>Called by</th>
              <th>Calls</th>
              <th>State</th>
            </tr>
          </thead>
          <tbody>
            {names.map((name) => {
              const { title, does } = role(name, manifest);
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
                  <td>{titles(callersOf(edges, name), manifest) || "None recorded"}</td>
                  <td>{titles(calledBy(edges, name), manifest) || "None recorded"}</td>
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
  const { cases, manifest, compareTraces } = useLive();
  const v2 = process.env.NEXT_PUBLIC_EXHIBIT_V2 === "1";
  const observe = !manifest || compareTraces;
  const { reviewer } = useSignIn();
  const recent = useLoad(observe ? reviewer?.name ?? null : null, () =>
    request<{
      items: ServiceSummary[];
      edges: Edge[];
      trace_count: number;
    }>("/api/v1/services"),
  );
  const refresh = recent.reload;
  useEffect(() => {
    if (!observe || !reviewer) return;
    const timer = setInterval(refresh, 30000);
    return () => clearInterval(timer);
  }, [refresh, observe, reviewer]);
  const map = useRef<HTMLElement>(null);
  const [full, setFull] = useState(false);
  const [error, setError] = useState("");
  const [picked, setPicked] = useState("");
  // Cases refresh often. Only redraw when a connection or a mark changes.
  const signature = JSON.stringify([
    observe ? [...(recent.data?.edges ?? []), ...serviceEdges(cases ?? [])] : [],
    (observe ? cases ?? [] : [])
      .filter((item) => caseState(item).open)
      .map((item) => [item.service, item.status === "rejected"
        ? "" : item.corrected_cause?.service ?? item.causes[0]?.service ?? ""]),
  ]);
  const { edges, marks } = useMemo(() => {
    const [found, open] = JSON.parse(signature) as [
      ReturnType<typeof serviceEdges>,
      [string, string][],
    ];
    const marked: Record<string, Mark> = Object.create(null);
    for (const [service] of open) marked[service] = "alert";
    for (const [, cause] of open) if (cause) marked[cause] = "cause";
    return { edges: mapEdges(found, manifest), marks: marked };
  }, [signature, manifest]);
  const names = [
    ...new Set([
      ...edges.flatMap((edge) => [edge.caller, edge.callee]),
      ...(observe ? cases ?? [] : []).map((item) => item.service),
      ...(observe ? recent.data?.items ?? [] : []).map((item) => item.service),
      ...(manifest?.services ?? []).map((item) => item.id),
      ...Object.keys(marks),
    ]),
  ].sort();
  const known = observe ? recent.data?.items : undefined;
  const services = useMemo(() => known ?? [], [known]);
  const describe = useCallback(
    (name: string) => {
      const { title, does } = role(name, manifest);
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
    [marks, services, manifest],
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
  const related = (observe ? cases ?? [] : []).filter(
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
      {v2 && <Suspense fallback={null}><ServiceMapImport /></Suspense>}
      <section className="work-panel map-panel" ref={map}>
        <div className="panel-head">
          <h2>Services</h2>
          <span className="quiet-note">
            {!observe ? manifest?.github ? "GitHub source scan" : "Declared connections only" : recent.data ? `Jaeger · ${recent.data.trace_count} recent traces and saved incident calls` :
              recent.error ? "Jaeger unavailable · saved case connections only" : "Checking recent traces…"}
          </span>
          {observe && recent.error && <Tag tone="act">Partial map</Tag>}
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
                value={names.includes(picked) ? picked : ""}
                onChange={(event) => setPicked(event.target.value)}
              >
                <option value="">Choose a service</option>
                {names.map((name) => (
                  <option key={name} value={name}>
                    {role(name, manifest).title === name
                      ? name
                      : `${role(name, manifest).title} (${name})`}
                  </option>
                ))}
              </select>
              <p className="map-key">
                <span className="map-alert">Raised an alert</span>
                <span className="map-cause">Likely cause</span>
                {names.length} services, {edges.length} connections. Choose a
                box to highlight its connections.
              </p>
            </div>
            <Problem>{error}</Problem>
            {manifest && <p className="quiet-note">
              {manifest.github ? "Dashed lines show dependencies inferred from GitHub files." : "Dashed lines are declared only. Solid lines were observed in traces."}
            </p>}
            <CaseMap
              edges={edges}
              extra={names}
              marks={marks}
              describe={describe}
              picked={names.includes(picked) ? picked : ""}
              onSelect={choose}
            />
          </>
        ) : (
          <Waiting title="No services yet">
            Services appear here after the first investigation.
          </Waiting>
        )}
      </section>
      {picked && names.includes(picked) && (
        <section className="work-panel" id="service-details">
          <div className="panel-head">
            <h2>{role(picked, manifest).title}</h2>
            <code className="tech-name">{picked}</code>
            <button className="control" onClick={() => setPicked("")}>
              Show all services
            </button>
          </div>
          <div className="case-body">
            <About service={picked} edges={edges} />
            {observe && <ServiceReadings service={picked} />}
            {observe && (
              <ServiceInspector
                key={picked}
                service={picked}
                edges={edges}
                cases={cases ?? []}
                onSelect={setPicked}
              />
            )}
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
