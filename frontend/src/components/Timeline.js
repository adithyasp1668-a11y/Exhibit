"use client";

import ExhibitTag from "@/components/ExhibitTag";
import { PanelHeading } from "@/components/ui";
import { fmtClock } from "@/lib/format";

export default function Timeline({ items = [], letters, selectedExhibitId, onSelectExhibit }) {
  if (!items.length) return null;
  const sorted = [...items].sort((a, b) => Date.parse(a.time) - Date.parse(b.time));
  return (
    <section className="skeuo-panel rounded-xl p-4 sm:p-5 space-y-3" aria-labelledby="timeline-heading">
      <PanelHeading
        title={<span id="timeline-heading">Incident timeline</span>}
        hint="From the first signal to the latest decision. Times in UTC."
      />
      <ol className="skeuo-well rounded-lg p-3 relative">
        {sorted.map((item, idx) => (
          <li key={`${item.time}-${idx}`} className="relative pl-5 pb-3 last:pb-0">
            <span
              className="absolute left-[5px] top-[7px] bottom-0 w-px bg-[#2d323c]"
              aria-hidden="true"
              style={{ display: idx === sorted.length - 1 ? "none" : undefined }}
            />
            <span
              className="absolute left-0 top-[3px] w-[11px] h-[11px] rounded-full border-2 border-[#3b82f6] bg-[#15181c]"
              aria-hidden="true"
            />
            <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
              <time dateTime={item.time} className="font-mono text-[11px] text-[#98a0ad]">
                {fmtClock(item.time)}
              </time>
              <span className="text-xs text-[#e2e5ea]">{item.text}</span>
              {item.exhibits?.map((exId) => (
                <ExhibitTag
                  key={exId}
                  id={exId}
                  letter={letters.get(exId)}
                  size="xs"
                  active={selectedExhibitId === exId}
                  onSelect={onSelectExhibit}
                />
              ))}
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}
