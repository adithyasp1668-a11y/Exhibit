"use client";

import { request } from "@/lib/live/client";
import { useSample } from "@/lib/live/sample";
import { readMappedSource, sourceRef, type MappedSource } from "@/lib/live/mapped-source";
import { parseServiceManifest } from "@/lib/live/service-map";
import type { Case } from "@/lib/live/types";
import { useLive, useLoad, useSignIn } from "./provider";

export function useMappedSource(item?: Case) {
  const { reviewer } = useSignIn();
  const { link, manifest, config } = useLive();
  const sample = useSample();
  const active = item && reviewer && link === "online" && !sample;
  const configured = item && config?.repositories?.[item.service];
  const map = manifest?.github ? manifest : undefined;
  const key = active ? JSON.stringify([reviewer.name, item.id, item.service, configured,
    map?.services.map(s => [s.id, s.repository, s.revision])]) : null;
  const lookup = useLoad(key, async () => {
    if (!item) return;
    const connection = await request<{repositories: string[]}>("/api/v2/github/connection");
    if (!connection.repositories.length) return;
    const scanned = map ?? parseServiceManifest(JSON.stringify(await request(
      "/api/v2/github/service-map", {method:"POST"}, 60000)));
    const ref = sourceRef(item.service, scanned.services, connection.repositories, configured);
    if (!ref) throw new Error("No unique GitHub service matched “" + item.service + "”. Check its exact name on the Service map.");
    return ref;
  });
  const ref = lookup.data;
  const source = useLoad(ref ? JSON.stringify([key, ref]) : null, async () => {
    if (item && ref) return readMappedSource(ref, item.alert_name + " " + item.summary);
  });
  return { ref, data: source.data, loading: lookup.loading || source.loading,
    error: lookup.error || source.error, retry: lookup.error ? lookup.reload : source.reload };
}

export function ScannedFiles({source}: {source: MappedSource}) {
  return <div className="case-body git-review">
    <section className="stack">
      <h2>Source from Service map</h2>
      <p><strong>{source.repository}</strong> · <code>{source.revision.slice(0, 10)}</code> · {source.files} files read</p>
      <p className="quiet-note">Read-only excerpts from the scanned commit. The deployed revision and cause still need verification.</p>
      {source.passages.map((part, index) => (
        <details className="more" key={part.path} open={index === 0}>
          <summary>{part.path} · lines {part.start}–{part.start + part.lines.length - 1}</summary>
          <pre className="git-patch" tabIndex={0}>{part.lines.map((line, i) =>
            <span key={i}>{part.start + i}  {line}</span>)}</pre>
          <a className="text-link" href={part.url} target="_blank" rel="noopener noreferrer">View these lines on GitHub ↗</a>
        </details>
      ))}
    </section>
  </div>;
}
