"use client";
import Link from "next/link";
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Expand, Minimize } from "lucide-react";
import { Problem, Waiting } from "@/components/live/bits";
import { CaseMap, type Mark } from "@/components/live/case-map";
import { useLive } from "@/components/live/provider";
import { boxOf, useRepositoryMap } from "@/components/live/repository-map";
import { ServiceMapImport } from "@/components/live/service-map-import";
import { Heading } from "@/components/workspace/common";
import {
  calledBy,
  callersOf,
  dependents,
} from "@/lib/live/services";
import { mapEdges, type MapEdge, type ServiceManifest } from "@/lib/live/service-map";
import { alertTitle, caseState } from "@/lib/live/cases";
import { commitLink } from "@/lib/live/git-review";
import type { Edge } from "@/lib/live/types";

function role(name: string, manifest?: ServiceManifest) {
  const defined = manifest?.services.find((item) => item.id === name);
  if (defined) return { title: defined.label, does: `${defined.kind} · ${defined.provider}` };
  return { title: name, does: null };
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
            <span>Inferred from repository files</span>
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
  onSelect,
}: {
  names: string[];
  edges: Edge[];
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
            </tr>
          </thead>
          <tbody>
            {names.map((name) => {
              const { title, does } = role(name, manifest);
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
  const { manifest: currentMap, cases, config } = useLive();
  useRepositoryMap();
  const manifest = currentMap?.github ? currentMap : undefined;
  const v2 = process.env.NEXT_PUBLIC_EXHIBIT_V2 === "1";
  const map = useRef<HTMLElement>(null);
  const [full, setFull] = useState(false);
  const [error, setError] = useState("");
  const [picked, setPicked] = useState("");
  const edges = useMemo(() => mapEdges([], manifest), [manifest]);
  const names = (manifest?.services ?? []).map((service) => service.id).sort();
  const describe = useCallback(
    (name: string) => {
      const { title, does } = role(name, manifest);
      return (
        <>
          <strong>{title}</strong>
          {title !== name && <code>{name}</code>}
          <em>{does}</em>
        </>
      );
    },
    [manifest],
  );
  const open = (cases ?? []).filter((item) => caseState(item).open);
  const marks: Record<string, Mark> = {};
  const failing: Record<string, typeof open> = {};
  for (const item of open) {
    const box = boxOf(item.service, manifest, config?.repositories);
    if (!box) continue;
    for (const caller of dependents(edges, box)) marks[caller] ??= "alert";
    marks[box] = "cause";
    (failing[box] ??= []).push(item);
  }
  const choose = (name: string) => {
    setPicked(name);
    // The details open below the map, out of sight on most screens.
    requestAnimationFrame(() =>
      document
        .getElementById("service-details")
        ?.scrollIntoView({ block: "nearest" }),
    );
  };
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
          {manifest && <span className="quiet-note">GitHub source scan</span>}
          {manifest &&           <button className="control" onClick={toggle}>
            {full ? <Minimize size={15} /> : <Expand size={15} />}{" "}
            {full ? "Exit full screen" : "Full screen"}
          </button>}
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
                {names.length} services, {edges.length} connections. Choose a
                box to highlight its connections.
              </p>
            </div>
            <Problem>{error}</Problem>
            {Object.keys(failing).length > 0 && (
              <>
                <p className="map-key">
                  <span className="map-cause">Has an open incident</span>
                  <span className="map-alert">Can be affected</span>
                </p>
                <ul className="plain-list">
                  {Object.entries(failing).flatMap(([box, items]) =>
                    items.map((item) => (
                      <li key={item.id}>
                        <Link className="text-link" href={`/incidents/${item.id}`}>{alertTitle(item.alert_name)}</Link>
                        <span>
                          {role(box, manifest).title} ({item.service}), can affect {titles(dependents(edges, box), manifest) || "no other service"}
                        </span>
                      </li>
                    )),
                  )}
                </ul>
              </>
            )}
            <p className="quiet-note">Dashed lines show dependencies inferred from repository files.</p>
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
            Connect GitHub and scan a repository to build your service map.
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
          </div>
        </section>
      )}
      {names.length > 0 && (
        <Directory
          names={names}
          edges={edges}
          onSelect={choose}
        />
      )}
    </>
  );
}
