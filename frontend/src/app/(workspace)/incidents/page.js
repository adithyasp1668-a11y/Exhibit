"use client";

import { Button, EmptyState, Field, LoadingPanel } from "@/components/Controls";

import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { IS_MOCK_MODE, injectFault, listIncidents, resetMockData, submitAlert } from "@/api";
import FaultLab from "@/components/FaultLab";
import { AlertIcon } from "@/components/Icons";
import { ErrorNotice, SeverityBadge, STATUS_STYLE, StatusBadge } from "@/components/ui";
import { useBackend } from "@/lib/backend";
import { ALERT_PRESETS, BOUTIQUE_SERVICES } from "@/lib/constants";
import InvestigationHistory from "@/components/InvestigationHistory";
import { defaults, useInboxFilters } from "@/components/InboxProvider";
import { matchesFilters, matchesQueue, needsAttention, pendingAction, priority } from "@/lib/queues.mjs";
import { fmtClock, fmtDateTime, timeAgo } from "@/lib/format";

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

  const label = "block text-caption font-mono text-muted mb-1";

  return (
    <form onSubmit={handleSubmit} className="ex-enter ex-panel rounded-xl p-5 space-y-4" aria-labelledby="submit-heading">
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
          <Field
            id="f-service"
            list="known-services"
            required
            value={form.service}
            onChange={(e) => set({ service: e.target.value })}
            placeholder="e.g. my-api-gateway, checkoutservice"
            className="font-mono"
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
          <Field id="f-name" required value={form.alert_name} onChange={(e) => set({ alert_name: e.target.value })} className="font-mono" />
        </div>
        <div>
          <label htmlFor="f-severity" className={label}>
            Severity
          </label>
          <Field as="select" id="f-severity" value={form.severity} onChange={(e) => set({ severity: e.target.value })} className="font-mono">
            <option value="critical">critical</option>
            <option value="high">high</option>
            <option value="warning">warning</option>
          </Field>
        </div>
        <div>
          <label htmlFor="f-metric" className={label}>
            Metric
          </label>
          <Field id="f-metric" required value={form.metric} onChange={(e) => set({ metric: e.target.value })} className="font-mono" />
        </div>
        <div>
          <label htmlFor="f-threshold" className={label}>
            Threshold
          </label>
          <Field id="f-threshold" required value={form.threshold} onChange={(e) => set({ threshold: e.target.value })} className="font-mono" />
        </div>
        <div>
          <label htmlFor="f-observed" className={label}>
            Observed value
          </label>
          <Field id="f-observed" value={form.observed_value} onChange={(e) => set({ observed_value: e.target.value })} className="font-mono" />
        </div>
        <div className="sm:col-span-3">
          <label htmlFor="f-summary" className={label}>
            Summary (optional)
          </label>
          <Field
            id="f-summary"
            value={form.summary}
            onChange={(e) => set({ summary: e.target.value })}
            placeholder="What the alert looks like from the outside, e.g. Product pages load slowly"
            className="font-sans"
          />
        </div>
      </div>

      <ErrorNotice error={error} />

      <div className="flex justify-end gap-2">
        <Button onClick={onCancel}>Cancel</Button>
        <Button type="submit" tone="confirm" busy={submitting}>
          {submitting ? "Creating incident…" : "Create incident"}
        </Button>
      </div>
    </form>
  );
}

export default function InboxPage() {
  return <Suspense fallback={<LoadingPanel>Loading inbox…</LoadingPanel>}><Inbox /></Suspense>;
}

function Inbox() {
  const router = useRouter();
  const { config } = useBackend();
  const [incidents, setIncidents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [demoError, setDemoError] = useState(null);
  const [filters, update] = useInboxFilters();
  const { queue: filter, query, from, to, service, severity, history } = filters;
  const invalidRange = from && to && from > to;
  const active = [service, severity, from, to].filter(Boolean).length;
  const [expanded, setExpanded] = useState(Boolean(active));
  const clear = () => update({ ...defaults, history });
  const showForm = useSearchParams().get("new") === "1";
  const setShowForm = (open) => router.replace(open ? "/incidents?new=1" : "/incidents", { scroll: false });
  const [showGuide, setShowGuide] = useState(false);
  const [runningDemo, setRunningDemo] = useState(false);
  const [updated, setUpdated] = useState(null);
  const [now, setNow] = useState(() => Date.now());

  const load = useCallback(async () => {
    try {
      setIncidents(await listIncidents());
      setUpdated(Date.now());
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

  const scope = useMemo(() => incidents.filter(inc =>
    matchesFilters(inc, { queue: "all", query, from, to, service, severity })
  ), [incidents, query, from, to, service, severity]);

  const counts = useMemo(() => {
    const c = { all: scope.length };
    for (const key of [...STATUS_FILTERS.slice(1), "critical", "decisions"]) {
      c[key] = scope.filter(inc => matchesQueue(inc, key)).length;
    }
    return c;
  }, [scope]);

  const filtered = useMemo(() => scope.filter(inc => matchesQueue(inc, filter))
    .sort((a, b) => priority(a) - priority(b)), [scope, filter]);

  const services = useMemo(() => {
    const totals = new Map();
    for (const inc of scope.filter(needsAttention)) {
      totals.set(inc.service, (totals.get(inc.service) || 0) + 1);
    }
    return [...totals].sort((a, b) => b[1] - a[1]);
  }, [scope]);
  const canSimulate = IS_MOCK_MODE || config?.data_source === "simulated";

  const handleReset = async () => {
    clear();
    resetMockData();
    setLoading(true);
    await load();
  };

  const handleRunLiveDemo = async () => {
    if (!canSimulate) return;
    setRunningDemo(true);
    setDemoError(null);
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
      setDemoError(err);
    } finally {
      setRunningDemo(false);
    }
  };

  return (
    <div className="ex-route space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-foreground">
            Incident inbox
          </h1>
          <p className="mt-2 flex items-center flex-wrap gap-2 text-xs text-muted">
            <span className={error ? "text-critical" : "text-ice"}>
              {error ? "Refresh failed" : IS_MOCK_MODE ? "Sample data" : loading ? "Connecting" : "Inbox connected"}
            </span>
            {updated && <span>· {error ? "Last successful sync" : "Updated"} {fmtClock(updated)} UTC</span>}
            <button className="text-ice hover:underline px-1 py-1" disabled={loading} onClick={load}>Refresh</button>
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setShowForm(!showForm)}
            aria-expanded={showForm}
            className="ex-btn ex-btn-primary px-2 sm:px-4 min-h-11 rounded-lg text-xs font-semibold"
          >
            <AlertIcon className="w-4 h-4" />
            {showForm ? "Close form" : "Submit Alert"}
          </button>
          {canSimulate && <button
            type="button"
            disabled={runningDemo}
            onClick={handleRunLiveDemo}
            className="ex-btn px-2 sm:px-3.5 min-h-11 rounded-lg text-xs font-semibold"
          >
            {runningDemo ? "Launching…" : <span>▶ Simulate<span className="hidden sm:inline"> Incident</span></span>}
          </button>}
          <button
            type="button"
            onClick={() => setShowGuide((v) => !v)}
            aria-label="How it works" aria-expanded={showGuide}
            className="ex-btn px-2 sm:px-3 min-h-11 rounded-lg text-xs font-mono text-muted"
          >
            <span className="sm:hidden">?</span><span className="hidden sm:inline">{showGuide ? "Hide guide" : "? How it works"}</span>
          </button>
        </div>
      </div>

      <ErrorNotice error={demoError} onRetry={handleRunLiveDemo} />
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
              { num: "3", color: "bg-[#112a26] border-[#14b8a6] text-[#99f6e4]", step: "Inspect evidence", desc: "Check each claim against its cited exhibits." },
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

      {updated && !loading && !invalidRange && (
        <section aria-label="Incident overview" className="space-y-3">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-2 sm:gap-3">
            {[
              ["critical", "Critical", "Needs attention", "text-critical"],
              ["new", "New", "Not started", "text-ice"],
              ["investigating", "Investigating", "In progress", "text-warning"],
              ["decisions", "Decisions", "Review or action", "text-review"],
            ].map(([key, label, hint, color]) => (
              <button key={key} aria-pressed={filter === key}
                onClick={() => { update({ queue: filter === key ? "all" : key }); }}
                className="ex-panel min-w-0 rounded-xl p-3 sm:p-4 text-left transition-colors hover:border-strong aria-pressed:border-accent aria-pressed:bg-accent/10">
                <span className="flex items-center justify-between gap-1 text-xs sm:text-sm font-medium">
                  {label}<span aria-hidden="true" className={color}>↗</span>
                </span>
                <span className={`block my-1 text-3xl font-semibold tabular-nums ${color}`}>{counts[key]}</span>
                <span className="block text-xs text-muted">{hint}</span>
              </button>
            ))}
          </div>
          <details className="ex-well px-4 rounded-xl text-xs text-muted">
            <summary className="cursor-pointer py-3 text-copy">
              {services.length} {services.length === 1 ? "service" : "services"} with cases needing attention
              <span className="ml-2 text-muted">· {counts.failed} failed investigations</span>
            </summary>
            <p>Counts use the alert service for new, running or failed investigations and pending decisions. They do not measure uptime. Critical cases can also appear in other queues.</p>
            <ul className="grid sm:grid-cols-2 gap-x-6 py-3">
              {services.map(([name, count]) => (
                <li key={name} className="flex items-center justify-between gap-3 border-t border-line py-2">
                  <span className="font-mono text-copy [overflow-wrap:anywhere]">{name}</span>
                  <span className="text-ice">{count}</span>
                </li>
              ))}
            </ul>
          </details>
        </section>
      )}

      {config?.data_source === "simulated" && (
        <details className="ex-panel rounded-xl px-4">
          <summary className="cursor-pointer py-3 text-sm text-ice">Simulator controls and telemetry sources</summary>
          <FaultLab onAlert={load} />
        </details>
      )}
      {showForm && (
        <SubmitAlertForm
          onCancel={() => setShowForm(false)}
          onCreated={(created) => {
            setIncidents((prev) => [created, ...prev]);
            router.push(`/incidents/${created.id}`);
          }}
        />
      )}

      <ErrorNotice error={error} onRetry={load} />
      <div className="space-y-3">
        <div className="flex items-center flex-wrap gap-2">
          {["Inbox", "History"].map((name, i) => (
            <button key={name} aria-pressed={history === Boolean(i)} onClick={() => update({ history: Boolean(i) })}
              className="ex-btn min-h-10 px-3 text-sm rounded-lg aria-pressed:bg-accent/15 aria-pressed:text-ice aria-pressed:border-accent">{name}</button>
          ))}
          <button className="ex-btn min-h-10 rounded-lg px-3 text-sm" aria-expanded={expanded}
            onClick={() => setExpanded(!expanded)}>Filters{active ? " · " + active : ""}</button>
          {(active > 0 || query || filter !== "all") && <button onClick={clear} className="text-ice text-sm py-2">Clear all</button>}
          {updated && !invalidRange && <span role="status" className="ml-auto text-xs text-muted">{filtered.length} of {incidents.length} cases</span>}
        </div>
        {expanded && (
          <div className="grid sm:grid-cols-2 xl:grid-cols-4 gap-3 ex-panel p-3 rounded-xl">
            {[["service", "Alert service"], ["severity", "Severity"]].map(([key, label]) => (
              <label key={key} className="text-xs text-muted min-w-0">{label}
                <select value={filters[key]} onChange={e => update({ [key]: e.target.value })}
                  className="ex-well block mt-1 w-full min-h-10 rounded-lg px-2 text-sm text-foreground">
                  <option value="">Any</option>
                  {[...new Set([...incidents.map(inc => inc[key]), filters[key]].filter(Boolean))].sort().map(value =>
                    <option key={value} value={value}>{value}</option>)}
                </select>
              </label>
            ))}
            {[["from", "Fired from (UTC)"], ["to", "Through (UTC)"]].map(([key, label]) => (
              <label key={key} className="text-xs text-muted min-w-0">{label}
                <input type="date" value={filters[key]} onChange={e => update({ [key]: e.target.value })}
                  className="ex-well block mt-1 w-full min-h-10 rounded-lg px-2 text-sm text-foreground [color-scheme:dark]" />
              </label>
            ))}
          </div>
        )}
        {invalidRange && <p role="alert" className="text-critical text-sm">Choose an end date on or after the start date.</p>}
      <div className="flex flex-wrap items-center gap-2">
        <select aria-label="Incident queue" value={filter} onChange={event => update({ queue: event.target.value })}
          className="ex-well min-h-10 max-w-full rounded-lg px-3 text-sm text-foreground">
          {[...STATUS_FILTERS, "critical", "decisions"].map(key => (
            <option key={key} value={key}>
              {STATUS_STYLE[key]?.label || { all: "All incidents", critical: "Critical queue", decisions: "Pending decisions" }[key]}
              {updated ? " (" + counts[key] + ")" : ""}
            </option>
          ))}
        </select>
        <div className="flex flex-1 flex-wrap items-center gap-2 min-w-[min(100%,16rem)]">
          <label htmlFor="inbox-search" className="sr-only">
            Search incidents
          </label>
          <Field
            id="inbox-search"
            type="search"
            value={query}
            onChange={(e) => update({ query: e.target.value })}
            placeholder="Search cases, causes or reviewers"
            className="flex-1 min-w-0 w-full"
          />
          {IS_MOCK_MODE && (
            <button type="button" onClick={handleReset} className="ex-btn px-2 sm:px-3 min-h-10 rounded-md text-xs shrink-0" aria-label="Reset sample data" title="Restore the sample case files">
              <span>Reset<span className="hidden sm:inline"> sample data</span></span>
            </button>
          )}
        </div>
      </div>

      </div>
      {invalidRange ? null : loading ? (
        <LoadingPanel>Loading incidents…</LoadingPanel>
      ) : error && !incidents.length ? null : filtered.length === 0 ? (
        <EmptyState
          title={incidents.length ? "No incidents match this view." : "No incidents yet."}
          hint={incidents.length ? "Clear the search or pick another status." : "Submit an alert or wait for Alertmanager."}
        >
          {incidents.length ? (
            <button
              type="button"
              onClick={() => {
                clear();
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
        </EmptyState>
      ) : history ? (
        <InvestigationHistory incidents={filtered} />
      ) : (
        <ul className="space-y-3 [overflow-wrap:anywhere]">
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
                        <span className="font-mono text-label text-ice font-bold">
                          AI estimate {Math.round(topCause.confidence * 100)}%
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
                    {inc.status === "new" ? "Investigate" : inc.status === "diagnosed" ? "Review" : pendingAction(inc) ? "Review action" : "Open case file"}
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
