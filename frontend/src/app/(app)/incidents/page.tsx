"use client";
import { useState } from "react";
import { Plus, Search } from "lucide-react";
import {
  EmptyTable,
  Heading,
  OfflineBadge,
  Panel,
} from "@/components/workspace/common";

export default function IncidentsPage() {
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("All states");
  const [severity, setSeverity] = useState("All severities");
  const [sort, setSort] = useState("Newest first");
  return (
    <>
      <Heading
        title="Incidents"
        description="Triage alerts, inspect affected services, and follow case history."
      >
        <button disabled className="control">
          <Plus size={15} /> Manual alert
        </button>
      </Heading>
      <Panel title="Incident inbox" action={<OfflineBadge />}>
        <div className="filter-row">
          <label className="search-box">
            <Search size={15} />
            <input
              aria-label="Search incidents"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search incidents or services"
            />
          </label>
          <select
            aria-label="Incident state"
            value={status}
            onChange={(e) => setStatus(e.target.value)}
          >
            {[
              "All states",
              "Open",
              "Investigating",
              "Awaiting review",
              "Reviewed",
              "Partially recovered",
              "Resolved",
              "Closed without fault",
            ].map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
          <select
            aria-label="Severity"
            value={severity}
            onChange={(e) => setSeverity(e.target.value)}
          >
            {["All severities", "Critical", "High", "Medium", "Low"].map(
              (x) => (
                <option key={x}>{x}</option>
              ),
            )}
          </select>
          <select
            aria-label="Sort order"
            value={sort}
            onChange={(e) => setSort(e.target.value)}
          >
            {["Newest first", "Oldest first", "Severity"].map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
          {(query ||
            status !== "All states" ||
            severity !== "All severities" ||
            sort !== "Newest first") && (
            <button
              className="text-link"
              onClick={() => {
                setQuery("");
                setStatus("All states");
                setSeverity("All severities");
                setSort("Newest first");
              }}
            >
              Reset
            </button>
          )}
        </div>
        <EmptyTable
          columns={["Incident", "State", "Severity", "Service", "Opened (UTC)"]}
          title="Incident records unavailable"
          description="Connect the case service to search records and open incident details."
        />
      </Panel>
    </>
  );
}
