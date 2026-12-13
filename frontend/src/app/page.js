"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { IS_MOCK_MODE, injectFault, listIncidents, resetMockData, submitAlert } from "@/api";
import FaultLab from "@/components/FaultLab";
import { AlertIcon } from "@/components/Icons";
import { ErrorNotice, SeverityBadge, STATUS_STYLE, StatusBadge } from "@/components/ui";
import { useBackend } from "@/lib/backend";
import { ALERT_PRESETS, BOUTIQUE_SERVICES } from "@/lib/constants";
import { fmtDateTime, timeAgo } from "@/lib/format";

const STATUS_FILTERS = ["all", "new", "investigating", "diagnosed", "confirmed", "rejected", "failed"];

const EMPTY_FORM = {
  service: "productcatalogservice",
  preset: "latency",
  ...ALERT_PRESETS[0],
  severity: "critical",
  summary: "",
};

function SubmitAlertForm({ onCancel, onCreated }) {
  const [form, setForm] = useState({ ...EMPTY_FORM, alert_name: `ProductcatalogserviceHighLatency` });
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const set = (patch) => setForm((f) => ({ ...f, ...patch }));

  const applyPreset = (preset, service = form.service) => {
    const name = service.charAt(0).toUpperCase() + service.slice(1).replace(/-(\w)/g, (_, c) => c.toUpperCase());
    set({
      preset: preset.id,
      service,
      alert_name: `${name}${preset.alert_name}`,
      metric: preset.metric,
      threshold: preset.threshold,
      observed_value: preset.observed_value,
    });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
       
      const { preset, id, label, ...payload } = form;
      const created = await submitAlert({ ...payload, firing_time: new Date().toISOString() });
      onCreated(created);
    } catch (err) {
      setError(err);
      setSubmitting(false);
    }
  };

  const field = "ex-well w-full px-3 py-2 rounded text-xs text-foreground font-mono";
  const label = "block text-caption font-mono text-muted mb-1";

  return (
    <form onSubmit={handleSubmit} className="ex-panel rounded-xl p-5 space-y-4" aria-labelledby="submit-heading">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-2.5">
        <div>
          <h2 id="submit-heading" className="text-sm font-semibold text-foreground">
            Submit an alert
          </h2>
          <p className="text-xs text-muted">Creates an incident you can investigate. Alertmanager alerts arrive here on their own.</p>
        </div>
      </div>

      <fieldset>
        <legend className={label}>Alert type</legend>
        <div className="flex flex-wrap gap-2">
          {ALERT_PRESETS.map((p) => (
            <button
              key={p.id}
              type="button"
              aria-pressed={form.preset === p.id}
              onClick={() => applyPreset(p)}
              className={`ex-btn px-3 py-1.5 rounded-md text-xs ${form.preset === p.id ? "ex-btn-primary" : ""}`}
            >
              {p.label}
            </button>
          ))}
        </div>
      </fieldset>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div>
          <label htmlFor="f-service" className={label}>
            Service / Product Name
          </label>
          <input
            id="f-service"
            list="known-services"
            required
            value={form.service}
            onChange={(e) => set({ service: e.target.value })}
            placeholder="e.g. my-api-gateway, checkoutservice"
            className={field}
          />
          <datalist id="known-services">
            {BOUTIQUE_SERVICES.map((svc) => (
              <option key={svc} value={svc} />
            ))}
          </datalist>
        </div>
        <div>
          <label htmlFor="f-name" className={label}>
            Alert name
          </label>
          <input id="f-name" required value={form.alert_name} onChange={(e) => set({ alert_name: e.target.value })} className={field} />
        </div>
        <div>
          <label htmlFor="f-severity" className={label}>
            Severity
          </label>
          <select id="f-severity" value={form.severity} onChange={(e) => set({ severity: e.target.value })} className={field}>
            <option value="critical">critical</option>
            <option value="high">high</option>
            <option value="warning">warning</option>
          </select>
        </div>
        <div>
          <label htmlFor="f-metric" className={label}>
            Metric
          </label>
          <input id="f-metric" required value={form.metric} onChange={(e) => set({ metric: e.target.value })} className={field} />
        </div>
        <div>
          <label htmlFor="f-threshold" className={label}>
            Threshold
          </label>
          <input id="f-threshold" required value={form.threshold} onChange={(e) => set({ threshold: e.target.value })} className={field} />
        </div>
        <div>
          <label htmlFor="f-observed" className={label}>
            Observed value
          </label>
          <input id="f-observed" value={form.observed_value} onChange={(e) => set({ observed_value: e.target.value })} className={field} />
        </div>
        <div className="sm:col-span-3">
          <label htmlFor="f-summary" className={label}>
            Summary (optional)
          </label>
          <input
            id="f-summary"
            value={form.summary}
            onChange={(e) => set({ summary: e.target.value })}
            placeholder="What the alert looks like from the outside, e.g. Product pages load slowly"
            className={`${field} font-sans`}
          />
        </div>
      </div>

      <ErrorNotice error={error} />

      <div className="flex justify-end gap-2">
        <button type="button" onClick={onCancel} className="ex-btn px-3.5 py-1.5 rounded-md text-xs">
          Cancel
        </button>
        <button type="submit" disabled={submitting} className="ex-btn ex-btn-emerald px-4 py-1.5 rounded-md text-xs font-semibold">
          {submitting ? "Creating incident…" : "Create incident"}
        </button>
      </div>
    </form>
  );
}

export default function InboxPage() {
  const router = useRouter();
  const { config } = useBackend();
  const [incidents, setIncidents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [filter, setFilter] = useState("all");
  const [query, setQuery] = useState("");
  const [showForm, setShowForm] = useState(
    () => typeof window !== "undefined" && new URLSearchParams(window.location.search).get("new") === "1"
  );
  const [showGuide, setShowGuide] = useState(true);
  const [runningDemo, setRunningDemo] = useState(false);
  const [now, setNow] = useState(() => Date.now());

  const load = useCallback(async () => {
    try {
      setIncidents(await listIncidents());
      setError(null);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
      setNow(Date.now());
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    load();
  }, [load]);

  // Keep the list current while an investigation runs, and pick up alerts from Alertmanager.
  const anyRunning = incidents.some((i) => i.status === "investigating");
  useEffect(() => {
    if (!anyRunning && IS_MOCK_MODE) return undefined;
    const t = setInterval(() => !document.hidden && load(), anyRunning ? 2500 : 5000);
    return () => clearInterval(t);
  }, [anyRunning, load]);

  const counts = useMemo(() => {
    const c = { all: incidents.length };
    STATUS_FILTERS.slice(1).forEach((s) => (c[s] = incidents.filter((i) => i.status === s).length));
    return c;
  }, [incidents]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return incidents.filter(
      (inc) =>
        (filter === "all" || inc.status === filter) &&
        (!q ||
          [inc.id, inc.alert_name, inc.service, inc.summary, inc.causes?.[0]?.service]
            .filter(Boolean)
            .some((v) => v.toLowerCase().includes(q)))
    );
  }, [incidents, filter, query]);

  const handleReset = async () => {
    resetMockData();
    setLoading(true);
    await load();
  };

  const handleRunLiveDemo = async () => {
    setRunningDemo(true);
    setError(null);
    try {
      if (config?.data_source === "simulated") {
        await injectFault("S01");
        const fresh = await listIncidents();
        setIncidents(fresh);
        if (fresh[0]) {
          router.push(`/incidents/${fresh[0].id}?autorun=1`);
          return;
        }
      }
      const created = await submitAlert({
        alert_name: "FrontendHighLatency",
        service: "frontend",
        metric: "http_request_duration_p95_ms",
        threshold: "> 250ms for 2m",
        observed_value: "892ms",
        severity: "critical",
        summary: "Storefront pages loading slowly (demo incident)",
        firing_time: new Date().toISOString(),
      });
      router.push(`/incidents/${created.id}?autorun=1`);
    } catch (err) {
      setError(err);
    } finally {
      setRunningDemo(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col xl:flex-row xl:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-foreground">
            Find what broke{" "}
            <span className="text-ice">with proof, not guesses.</span>
          </h1>
          <p className="text-xs sm:text-sm text-muted mt-1 max-w-2xl">
            Every alert becomes a case file. Open one to inspect the ranked root causes, checkable telemetry exhibits, and human-approved fixes.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={() => setShowForm((v) => !v)}
            aria-expanded={showForm}
            className="ex-btn ex-btn-primary px-4 py-2 rounded-lg text-xs font-semibold"
          >
            <AlertIcon className="w-4 h-4" />
            {showForm ? "Close form" : "Submit Alert"}
          </button>
          <button
            type="button"
            disabled={runningDemo}
            onClick={handleRunLiveDemo}
            className="ex-btn px-3.5 py-2 rounded-lg text-xs font-semibold"
          >
            {runningDemo ? "Launching…" : "▶ Simulate Incident"}
          </button>
          <button
            type="button"
            onClick={() => setShowGuide((v) => !v)}
            className="ex-btn px-3 py-2 rounded-lg text-xs font-mono text-muted"
          >
            {showGuide ? "Hide guide" : "? How it works"}
          </button>
        </div>
      </div>

      {showGuide && (
        <section aria-label="How Exhibit works" className="ex-panel rounded-2xl p-4 sm:p-5">
          <div className="flex items-center justify-between mb-3">
            <span className="text-caption font-mono uppercase tracking-wider text-muted">
              How it works
            </span>
            <span className="text-caption text-muted">
              Simple 4-step workflow · Nothing changes without your approval
            </span>
          </div>
          <div className="ex-well rounded-xl p-3 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {[
              { num: "1", color: "bg-[#1e294b] border-accent text-ice", step: "Alert arrives", desc: "A service slows down or starts failing." },
              { num: "2", color: "bg-[#2b1d2e] border-[#a855f7] text-[#e9d5ff]", step: "AI checks clues", desc: "Gemini pulls only needed metrics, traces & logs." },
              { num: "3", color: "bg-[#112a26] border-[#14b8a6] text-[#99f6e4]", step: "Proof verified", desc: "Claims cite real exhibits; guesses stay Hypothesis." },
              { num: "4", color: "bg-[#122b20] border-positive text-positive", step: "You stay in control", desc: "Review proof and dry-run any fix before approving." },
            ].map((s) => (
              <div key={s.num} className="flex items-start gap-2.5 p-1.5">
                <span
                  className={`w-6 h-6 rounded-full border shrink-0 flex items-center justify-center font-mono text-caption font-bold ${s.color}`}
                >
                  {s.num}
                </span>
                <div>
                  <div className="text-xs font-semibold text-foreground">{s.step}</div>
                  <div className="text-caption text-muted mt-0.5 leading-snug">{s.desc}</div>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        {[
          { label: "Open", hint: "Needs investigation", val: counts.new + counts.investigating, led: "bg-warning", filter: "new" },
          { label: "Awaiting review", hint: "AI finished — your turn", val: counts.diagnosed, led: "bg-review", filter: "diagnosed" },
          { label: "Confirmed", hint: "Verified by human", val: counts.confirmed, led: "bg-positive", filter: "confirmed" },
          { label: "Rejected", hint: "Marked incorrect", val: counts.rejected, led: "bg-critical", filter: "rejected" },
        ].map((item) => (
          <button
            key={item.label}
            type="button"
            onClick={() => setFilter(item.filter)}
            className="ex-panel rounded-xl p-3.5 text-left hover:border-strong transition-colors"
          >
            <span className="flex items-center justify-between mb-1">
              <span className="text-caption font-mono text-copy">{item.label}</span>
              <span className={`ex-led ${item.led}`} aria-hidden="true" />
            </span>
            <span className="block text-label text-muted mb-1.5">{item.hint}</span>
            <span className="ex-well block rounded px-2.5 py-1.5 font-mono text-lg font-bold text-foreground">
              {loading ? "–" : item.val}
            </span>
          </button>
        ))}
      </div>

      {config?.data_source === "simulated" && <FaultLab onAlert={load} />}

      {showForm && (
        <SubmitAlertForm
          onCancel={() => setShowForm(false)}
          onCreated={(created) => {
            setIncidents((prev) => [created, ...prev]);
            router.push(`/incidents/${created.id}`);
          }}
        />
      )}

      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Filter by status">
          {STATUS_FILTERS.map((st) => (
            <button
              key={st}
              type="button"
              aria-pressed={filter === st}
              onClick={() => setFilter(st)}
              className={`ex-btn px-3 py-1.5 rounded-md text-xs ${filter === st ? "ex-btn-primary" : ""}`}
            >
              {st === "all" ? "All" : STATUS_STYLE[st].label}
              <span className="font-mono text-label opacity-75">{counts[st] ?? 0}</span>
            </button>
          ))}
        </div>
        <div className="flex items-center gap-2">
          <label htmlFor="inbox-search" className="sr-only">
            Search incidents
          </label>
          <input
            id="inbox-search"
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search by service, alert or ID"
            className="ex-well w-full lg:w-64 px-3 py-1.5 rounded-md text-xs text-foreground"
          />
          {IS_MOCK_MODE && (
            <button type="button" onClick={handleReset} className="ex-btn px-3 py-1.5 rounded-md text-xs shrink-0" title="Restore the sample case files">
              Reset sample data
            </button>
          )}
        </div>
      </div>

      <ErrorNotice error={error} onRetry={load} />

      {loading ? (
        <div className="ex-panel rounded-xl p-8 text-center text-xs font-mono text-muted" aria-busy="true">
          Loading incidents…
        </div>
      ) : error && !incidents.length ? null : filtered.length === 0 ? (
        <div className="ex-panel rounded-xl p-8 text-center space-y-3">
          <p className="text-sm text-foreground">
            {incidents.length ? "No incidents match this view." : "No incidents yet."}
          </p>
          <p className="text-xs text-muted">
            {incidents.length
              ? "Clear the search or pick another status."
              : "Alerts from Alertmanager appear here. You can also submit one yourself."}
          </p>
          {incidents.length ? (
            <button
              type="button"
              onClick={() => {
                setFilter("all");
                setQuery("");
              }}
              className="ex-btn px-3 py-1.5 rounded-md text-xs"
            >
              Show all incidents
            </button>
          ) : (
            <button type="button" onClick={() => setShowForm(true)} className="ex-btn ex-btn-primary px-3 py-1.5 rounded-md text-xs">
              Submit alert
            </button>
          )}
        </div>
      ) : (
        <ul className="space-y-3">
          {filtered.map((inc) => {
            const topCause = inc.causes?.[0];
            return (
              <li key={inc.id}>
                <Link
                  href={`/incidents/${inc.id}`}
                  className="ex-panel rounded-xl p-4 sm:p-5 flex flex-col md:flex-row md:items-center justify-between gap-4 hover:border-strong transition-colors group"
                >
                  <div className="space-y-1.5 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs text-muted">{inc.id}</span>
                      <StatusBadge status={inc.status} />
                      <SeverityBadge severity={inc.severity} />
                      <span className="text-xs font-mono text-ice">{inc.service}</span>
                    </div>

                    <h2 className="text-sm sm:text-base font-semibold text-foreground group-hover:text-white">{inc.summary}</h2>

                    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-caption font-mono text-muted">
                      <span>{inc.alert_name}</span>
                      <span>
                        {inc.observed_value} (threshold {inc.threshold})
                      </span>
                      <time dateTime={inc.firing_time} title={fmtDateTime(inc.firing_time)}>
                        fired {timeAgo(inc.firing_time, now)}
                      </time>
                    </div>

                    {topCause && (
                      <div className="ex-well rounded px-2.5 py-1.5 text-xs text-copy mt-2 inline-flex flex-wrap items-center gap-2">
                        <span className="font-mono text-label text-positive font-bold">
                          Top cause {Math.round(topCause.confidence * 100)}%
                        </span>
                        <span className="font-mono text-foreground">{topCause.service}</span>
                        <span className="text-muted">{topCause.summary}</span>
                      </div>
                    )}
                    {inc.status === "failed" && inc.error && (
                      <div className="text-caption font-mono text-critical">{inc.error}</div>
                    )}
                    {inc.status === "investigating" && (
                      <div className="text-caption font-mono text-warning">
                        Investigating: {inc.tool_log?.length || 0} step{inc.tool_log?.length === 1 ? "" : "s"} so far
                      </div>
                    )}
                  </div>

                  <span className="ex-btn ex-btn-primary px-4 py-2 rounded-md text-xs font-semibold shrink-0 self-start md:self-center">
                    {inc.status === "new" ? "Investigate" : inc.status === "diagnosed" ? "Review" : "Open case file"}
                  </span>
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
