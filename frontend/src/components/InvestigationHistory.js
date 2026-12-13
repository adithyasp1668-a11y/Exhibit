import Link from "next/link";
import { caseHistory } from "@/lib/queues.mjs";
import { fmtDateTime } from "@/lib/format";
import { StatusBadge } from "./ui";

export default function InvestigationHistory({ incidents }) {
  const cases = incidents.map(inc => {
    const events = caseHistory(inc);
    return { inc, events, latest: events[0]?.time || inc.firing_time };
  }).sort((a, b) => Date.parse(b.latest) - Date.parse(a.latest));

  return (
    <section aria-label="Investigation history" className="space-y-3 [overflow-wrap:anywhere]">
      <p className="text-xs text-muted">Latest recorded activity first. Dates filter when the alert fired. Reruns can replace earlier findings.</p>
      {cases.map(({ inc, events, latest }) => (
        <article key={inc.id} className="ex-panel rounded-xl p-4 space-y-3">
          <div className="flex flex-wrap items-center gap-3 text-xs">
            <Link data-case-link href={`/incidents/${inc.id}`} className="font-mono text-ice hover:underline">{inc.id} ↗</Link>
            <StatusBadge status={inc.status} />
            <time dateTime={latest} className="ml-auto text-muted">{fmtDateTime(latest)}</time>
          </div>
          <h2 className="text-sm font-semibold">{inc.summary}</h2>
          {events.length ? (
            <details>
              <summary className="cursor-pointer text-sm text-copy">{events.length} recorded {events.length === 1 ? "event" : "events"} · {events[0].title}</summary>
              <ol className="ml-1 mt-3 border-l border-edge pl-4 space-y-4">
                {events.map((event, index) => (
                  <li key={index} className="relative text-sm">
                    <span className="absolute -left-[1.3rem] top-1.5 size-2 bg-ice rounded-full" />
                    <time dateTime={event.time} className="font-mono text-xs text-muted">{fmtDateTime(event.time)}</time>
                    <p>{event.title}{event.actor && <span className="text-ice"> · {event.actor}</span>}</p>
                    {event.note && <p className="text-xs text-muted">{event.note}</p>}
                  </li>
                ))}
              </ol>
            </details>
          ) : <p className="text-xs text-muted">No recorded investigation events yet.</p>}
        </article>
      ))}
    </section>
  );
}
