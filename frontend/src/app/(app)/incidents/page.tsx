"use client";
import { useState } from "react";
import { Plus, Search } from "lucide-react";
import { CaseTable, LinkBadge, Waiting } from "@/components/live/bits";
import { CasePreview } from "@/components/live/case-preview";
import { useLive, useOverlay } from "@/components/live/provider";
import { Blank, Heading, Panel } from "@/components/workspace/common";
import { filterCases, type Filters } from "@/lib/live/cases";

const START: Filters = {
  query: "",
  state: "all",
  severity: "all",
  sort: "newest",
};

export default function IncidentsPage() {
  const { cases } = useLive();
  const open = useOverlay();
  const [filters, setFilters] = useState(START);
  const [previewId, setPreviewId] = useState("");
  // Found again on every refresh, so the panel shows the newest state.
  const preview = cases?.find((item) => item.id === previewId);
  const set = (change: Partial<Filters>) =>
    setFilters((now) => ({ ...now, ...change }));
  const found = filterCases(cases ?? [], filters);
  const levels = [...new Set((cases ?? []).map((item) => item.severity))];
  const changed = JSON.stringify(filters) !== JSON.stringify(START);
  return (
    <>
      <Heading
        title="Incidents"
        description="An incident is a reported problem. Open one to see who was affected, what Exhibit found and what to do next."
      >
        <button
          className="solid-link"
          onClick={() => open("alert")}
        >
          <Plus size={16} /> Report a failure
        </button>
      </Heading>
      <Panel title="All incidents" action={<LinkBadge />}>
        {cases?.length ? (
          <>
            <div className="filter-row">
              <label className="search-box">
                <Search size={15} />
                <input
                  aria-label="Search incidents"
                  value={filters.query}
                  onChange={(event) => set({ query: event.target.value })}
                  placeholder="Search incidents or services"
                />
              </label>
              <select
                aria-label="Status"
                value={filters.state}
                onChange={(event) =>
                  set({ state: event.target.value as Filters["state"] })
                }
              >
                <option value="all">Any status</option>
                <option value="mine">Waiting for a decision</option>
                <option value="open">Still open</option>
                <option value="done">Finished</option>
              </select>
              <select
                aria-label="Urgency"
                value={filters.severity}
                onChange={(event) => set({ severity: event.target.value })}
              >
                <option value="all">Any urgency</option>
                {levels.map((level) => (
                  <option key={level} value={level}>
                    {level[0]?.toUpperCase() + level.slice(1)}
                  </option>
                ))}
              </select>
              <select
                aria-label="Order"
                value={filters.sort}
                onChange={(event) =>
                  set({ sort: event.target.value as Filters["sort"] })
                }
              >
                <option value="newest">Newest first</option>
                <option value="oldest">Oldest first</option>
                <option value="severity">Most serious first</option>
              </select>
              {changed && (
                <button className="text-link" onClick={() => setFilters(START)}>
                  Reset
                </button>
              )}
            </div>
            {found.length ? (
              <CaseTable
                cases={found}
                columns={["case", "state", "severity", "service", "opened"]}
                onPreview={(item) => setPreviewId(item.id)}
              />
            ) : (
              <Blank icon={Search} title="Nothing matches">
                Try another word or reset the filters.
              </Blank>
            )}
          </>
        ) : (
          <Waiting title="No incidents">
            New alerts show up here. You can also report a problem yourself.
          </Waiting>
        )}
      </Panel>
      {preview && (
        <CasePreview item={preview} onClose={() => setPreviewId("")} />
      )}
    </>
  );
}
