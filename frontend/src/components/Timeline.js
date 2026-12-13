"use client";

import { useState } from "react";
import ExhibitTag from "@/components/ExhibitTag";
import { PanelHeading } from "@/components/ui";
import { timelineEvents } from "@/lib/timeline.mjs";

export default function Timeline({ incident, letters, context, selectedExhibitId, onSelectExhibit }) {
  const [filter, setFilter] = useState("All");
  const rows = timelineEvents(incident);
  const groups = {
    All: rows,
    Evidence: rows.filter(row => row.ids.length),
    Decisions: rows.filter(row => ["Diagnosis", "Review", "Action"].includes(row.origin)),
  };
  const runs = rows.filter(row => row.origin === "System" && row.text === "Investigation started").length;

  return (
    <section className="ex-panel rounded-xl p-4 sm:p-5 space-y-3 [overflow-wrap:anywhere]" aria-labelledby="timeline-heading">
      <PanelHeading title={<span id="timeline-heading">Incident timeline</span>}
        hint="Earliest first. Gemini reconstructs events from telemetry. Open a citation to check its source." />
      <p className="text-xs text-muted">
        {runs > 1 && <strong className="text-ice">{runs} recorded starts · </strong>}
        Reruns replace Gemini events. System history stays visible.
      </p>
      <div role="group" aria-label="Filter timeline" className="flex flex-wrap gap-2">
        {Object.entries(groups).map(([name, items]) => (
          <button type="button" key={name} aria-pressed={filter === name} onClick={() => setFilter(name)}
            className="text-xs rounded-full px-3 py-1.5 border border-line hover:border-strong aria-pressed:border-accent aria-pressed:bg-accent/10 aria-pressed:text-ice">
            {name} · {items.length}
          </button>
        ))}
      </div>
      {!groups[filter].length && <p role="status" className="text-sm text-muted">No events in this view yet.</p>}
      <ol className="ml-1 border-l border-edge pl-3 space-y-2">
        {groups[filter].map(row => {
          const active = context?.eventKey === row.key;
          return (
            <li key={row.key} className={`relative rounded-lg p-3 border space-y-1.5 ${active ? "bg-accent/10 border-ice" : "bg-well border-transparent"}`}>
              <span aria-hidden="true" className={`absolute -left-[18px] top-4 size-2.5 rounded-full ${row.origin === "Gemini" ? "bg-ice" : "bg-accent"}`} />
              <div className="flex flex-wrap justify-between gap-1 text-xs">
                <strong className="text-ice">{row.origin}</strong>
                <time dateTime={Number.isFinite(row.ms) ? row.time : undefined} className="font-mono text-muted">{row.stamp}</time>
              </div>
              <p className="text-sm text-copy">{row.text}</p>
              {row.note && <p className="text-xs text-muted">{row.note}</p>}
              {!!row.ids.length && (
                <div className="flex flex-wrap gap-2">
                  {row.ids.map(id => (
                    <ExhibitTag key={id} id={id} letter={letters.get(id)} active={active && selectedExhibitId === id}
                      onSelect={() => onSelectExhibit(id, { eventKey: row.key, ids: row.ids, text: row.text, label: row.origin + " · " + row.stamp })} />
                  ))}
                </div>
              )}
            </li>
          );
        })}
      </ol>
    </section>
  );
}
