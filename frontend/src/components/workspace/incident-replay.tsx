"use client";

import { useEffect, useState } from "react";
import { formatUtcTimestamp } from "@/lib/format";
import type { V2AuditPage } from "@/lib/v2/types";

export function IncidentReplay({ page }: { page: V2AuditPage }) {
  const [position, seek] = useState(0);
  const [playing, play] = useState(false);
  const events = [...page.items].sort((a, b) => a.id - b.id);
  const last = events.length - 1;
  const index = Math.min(position, last);
  const event = events[index];

  useEffect(() => {
    if (!playing || index >= last) return;
    const timer = setTimeout(() => {
      seek(index + 1);
      if (index + 1 >= last) play(false);
    }, 2200);
    return () => clearTimeout(timer);
  }, [playing, index, last]);

  if (!event) return null;
  function jump(next: number) {
    play(false);
    seek(next);
  }
  return <section className="record stack" aria-label="Historical incident replay">
    <div className="case-line"><h3>Incident replay</h3><span>Event {index + 1} of {events.length}</span></div>
    <p className="quiet-note">Read-only playback of {page.total > events.length ? `the latest ${events.length} of ${page.total}` : "recorded"} audit events. No actions or model requests are repeated.</p>
    <div aria-live="polite">
      <small>{formatUtcTimestamp(event.occurred_at)} · {event.actor} ({event.actor_type})</small>
      <h3>{event.kind.replaceAll("_", " ")} · {event.result.replaceAll("_", " ")}</h3>
      {event.reason && <p>{event.reason}</p>}
      {typeof event.data?.model_requests === "number" && <p>AI requests · {event.data.model_requests}</p>}
    </div>
    <input type="range" aria-label="Audit event" min={0} max={last} value={index}
      disabled={!last} onChange={(e) => jump(Number(e.target.value))} />
    <div className="case-line">
      <button className="control" disabled={!index} onClick={() => jump(index - 1)}>Previous event</button>
      <button className="control strong" disabled={!last} onClick={() => {
        if (index === last) seek(0);
        play(!playing);
      }}>{playing ? "Pause" : index === last ? "Replay" : "Play timeline"}</button>
      <button className="control" disabled={index === last} onClick={() => jump(index + 1)}>Next event</button>
    </div>
  </section>;
}
