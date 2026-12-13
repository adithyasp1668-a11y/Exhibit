"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  approveAction,
  blockAction,
  dryRunAction,
  getExhibit,
  getIncident,
  startInvestigation,
  streamInvestigation,
  submitReview,
} from "@/api";
import ActionGate from "@/components/ActionGate";
import CaseCopilot from "@/components/CaseCopilot";
import CaseFileButton from "@/components/CaseFileButton";
import CauseCard from "@/components/CauseCard";
import ExhibitViewer from "@/components/ExhibitViewer";
import InvestigationLog from "@/components/InvestigationLog";
import ReviewBar from "@/components/ReviewBar";
import ServiceBlastRadius from "@/components/ServiceBlastRadius";
import Timeline from "@/components/Timeline";
import { ErrorNotice, Notice, PanelHeading, SeverityBadge, StatusBadge } from "@/components/ui";
import { exhibitLetters, fmtDateTime } from "@/lib/format";

function firstCitedExhibit(inc) {
  return inc?.causes?.[0]?.claims?.find((c) => c.exhibits?.length)?.exhibits?.[0] || null;
}

function MetricsStrip({ metrics }) {
  if (!metrics) return null;
  const items = [
    { k: "Time to diagnosis", v: `${metrics.time_to_diagnosis_s}s` },
    { k: "Tokens", v: metrics.tokens_total?.toLocaleString("en-US") },
    { k: "Cost", v: `$${Number(metrics.cost_usd).toFixed(4)}` },
    { k: "Tool calls / retries", v: `${metrics.tool_calls} / ${metrics.retries}` },
    { k: "Attempts", v: metrics.attempts ? `${metrics.attempts} of ${metrics.max_attempts ?? 3}` : "1" },
    { k: "Model", v: metrics.model },
  ];
  return (
    <dl className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5 pt-3 border-t border-[#2d323c]">
      {items.map((m) => (
        <div key={m.k} className="skeuo-well rounded-md px-3 py-2 min-w-0">
          <dt className="text-[10px] font-mono text-[#98a0ad]">{m.k}</dt>
          <dd className="text-xs font-mono font-semibold text-[#eceef2] mt-0.5 truncate">{m.v}</dd>
        </div>
      ))}
    </dl>
  );
}

export default function InvestigationPage() {
  const { id } = useParams();
  const [incident, setIncident] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [streaming, setStreaming] = useState(false);
  const [streamError, setStreamError] = useState(null);
  const [starting, setStarting] = useState(false);
  const [reviewBusy, setReviewBusy] = useState(false);

  const [selectedExhibitId, setSelectedExhibitId] = useState(null);
  const [exhibit, setExhibit] = useState(null);
  const [exhibitLoading, setExhibitLoading] = useState(false);
  const [exhibitError, setExhibitError] = useState(null);

  const stopStreamRef = useRef(null);
  const viewerRef = useRef(null);
  const exhibitReq = useRef(0);

  const letters = useMemo(() => exhibitLetters(incident), [incident]);

  const loadExhibit = useCallback(async (exId) => {
    const req = ++exhibitReq.current;
    setSelectedExhibitId(exId);
    setExhibitError(null);
    if (!exId) {
      setExhibit(null);
      return;
    }
    setExhibitLoading(true);
    try {
      const data = await getExhibit(exId);
      if (req === exhibitReq.current) setExhibit(data);
    } catch (err) {
      if (req === exhibitReq.current) {
        setExhibit(null);
        setExhibitError(err.message);
      }
    } finally {
      if (req === exhibitReq.current) setExhibitLoading(false);
    }
  }, []);

  const selectExhibit = useCallback(
    (exId) => {
      loadExhibit(exId);
      // On narrow screens the viewer sits below the content: bring it into view.
      if (exId && viewerRef.current && !window.matchMedia("(min-width: 1024px)").matches) {
        const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        viewerRef.current.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
      }
    },
    [loadExhibit]
  );

  const refresh = useCallback(
    async ({ selectFirst = false } = {}) => {
      const data = await getIncident(id);
      setIncident(data);
      if (selectFirst) {
        const first = firstCitedExhibit(data);
        if (first) loadExhibit(first);
      }
      return data;
    },
    [id, loadExhibit]
  );

  const follow = useCallback(() => {
    stopStreamRef.current?.();
    setStreaming(true);
    setStreamError(null);
    stopStreamRef.current = streamInvestigation(
      id,
      (evt) => {
        if (evt.type === "tool_call" || evt.type === "attempt") {
           
          const { type, ...entry } = evt;
          if (type === "attempt") entry.kind = "attempt";
          setIncident((prev) =>
            !prev || prev.tool_log?.some((t) => t.step === entry.step)
              ? prev
              : { ...prev, tool_log: [...(prev.tool_log || []), entry] }
          );
        } else if (evt.type === "complete") {
          setStreamError(null);
          setStreaming(false);
          stopStreamRef.current?.();
          stopStreamRef.current = null;
          refresh({ selectFirst: true }).catch((err) => setError(err));
        } else if (evt.type === "error") {
          setStreaming(false);
          setStreamError(evt.message || "The investigation failed. Partial evidence is kept below.");
          refresh().catch(() => {});
        }
      },
      (err) => {
        setStreaming(false);
        setStreamError(err.message);
      }
    );
  }, [id, refresh]);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      let data = await refresh({ selectFirst: true });
      if (
        data.status === "new" &&
        typeof window !== "undefined" &&
        new URLSearchParams(window.location.search).get("autorun") === "1"
      ) {
        data = await startInvestigation(id);
        setIncident(data);
        follow();
      } else if (data.status === "investigating") {
        follow();
      }
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }, [id, refresh, follow]);

  useEffect(() => {
    // Fetch-on-mount: the page reads a live case file and may follow its stream.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    load();
    return () => {
      stopStreamRef.current?.();
      stopStreamRef.current = null;
    };
  }, [load]);

  const handleRun = async () => {
    setStarting(true);
    setStreamError(null);
    try {
      const updated = await startInvestigation(id);
      setIncident(updated);
      loadExhibit(null);
      follow();
    } catch (err) {
      setStreamError(err.message);
    } finally {
      setStarting(false);
    }
  };

  const handleReview = async (payload) => {
    setReviewBusy(true);
    try {
      setIncident(await submitReview(id, payload));
    } finally {
      setReviewBusy(false);
    }
  };

  // Action handlers update the action, then re-read the case file for its audit log and timeline.
  const withAction = (fn) => async (...args) => {
    const action = await fn(id, ...args);
    setIncident((prev) => ({ ...prev, proposed_action: action }));
    refresh().catch(() => {});
  };

  if (loading && !incident) {
    return (
      <div className="skeuo-panel rounded-xl p-8 text-center text-xs font-mono text-[#98a0ad]" aria-busy="true">
        Loading case file {id}…
      </div>
    );
  }

  if (error && !incident) {
    return (
      <div className="space-y-3">
        <ErrorNotice error={error} onRetry={load} />
        <Link href="/" className="skeuo-btn px-3 py-1.5 rounded text-xs">
          Back to inbox
        </Link>
      </div>
    );
  }

  if (!incident) return null;

  const busy = streaming || starting || incident.status === "investigating";
  const hasDiagnosis = incident.causes?.length > 0;
  const runLabel = busy ? "Investigating…" : hasDiagnosis ? "Rerun investigation" : "Start investigation";

  const log = (
    <InvestigationLog
      entries={incident.tool_log}
      streaming={busy}
      letters={letters}
      selectedExhibitId={selectedExhibitId}
      onSelectExhibit={selectExhibit}
      error={streamError || incident.error}
    />
  );

  return (
    <div className="space-y-6">
      {/* Alert header */}
      <header className="skeuo-panel rounded-xl p-4 sm:p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <nav aria-label="Breadcrumb" className="flex items-center gap-2.5 text-xs font-mono">
            <Link href="/" className="text-[#60a5fa] hover:underline">
              Inbox
            </Link>
            <span className="text-[#525866]" aria-hidden="true">
              /
            </span>
            <span className="text-[#eceef2] font-semibold" aria-current="page">
              {incident.id}
            </span>
          </nav>
          <div className="flex flex-wrap items-start gap-2">
            <CaseFileButton incident={incident} letters={letters} />
            <button
              type="button"
              disabled={busy}
              onClick={handleRun}
              className="skeuo-btn skeuo-btn-primary px-3.5 py-1.5 rounded-md text-xs font-semibold"
            >
              {runLabel}
            </button>
          </div>
        </div>

        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={incident.status} />
            <SeverityBadge severity={incident.severity} />
            {incident.data_source === "simulated" && (
              <span
                className="skeuo-badge px-2 py-0.5 rounded text-[10px] font-mono uppercase border bg-[#15181c] border-[#a16207] text-[#fbbf24]"
                title="The telemetry in this case file comes from the local cluster simulator, not a real cluster"
              >
                Simulated telemetry
              </span>
            )}
            {incident.runbook_used && (
              <span className="skeuo-badge px-2 py-0.5 rounded text-[10px] font-mono border bg-[#162032] border-[#3b82f6] text-[#93c5fd]">
                {incident.runbook_used}
              </span>
            )}
            {incident.adversarial_check && (
              <span
                className={`skeuo-badge px-2 py-0.5 rounded text-[10px] font-mono border ${
                  incident.adversarial_check.status === "passed"
                    ? "bg-[#122b20] border-[#10b981] text-[#6ee7b7]"
                    : "bg-[#2b2012] border-[#f59e0b] text-[#fde68a]"
                }`}
                title={incident.adversarial_check.note}
              >
                {incident.adversarial_check.status === "passed"
                  ? "Adversarial check: no conflicts"
                  : "Adversarial check: warning"}
              </span>
            )}
            <span className="text-[11px] font-mono text-[#98a0ad]">fired {fmtDateTime(incident.firing_time)}</span>
          </div>
          <h1 className="text-lg sm:text-2xl font-semibold text-[#eceef2] tracking-tight">{incident.summary}</h1>
          <dl className="flex flex-wrap gap-x-5 gap-y-1 text-xs font-mono text-[#98a0ad]">
            <div>
              <dt className="inline">alert </dt>
              <dd className="inline text-[#eceef2]">{incident.alert_name}</dd>
            </div>
            <div>
              <dt className="inline">service </dt>
              <dd className="inline text-[#eceef2]">{incident.service}</dd>
            </div>
            <div>
              <dt className="inline">metric </dt>
              <dd className="inline text-[#eceef2] break-all">{incident.metric}</dd>
            </div>
            <div>
              <dt className="inline">threshold </dt>
              <dd className="inline text-[#fbbf24]">{incident.threshold}</dd>
            </div>
            <div>
              <dt className="inline">observed </dt>
              <dd className="inline text-[#f87171] font-semibold">{incident.observed_value}</dd>
            </div>
          </dl>
        </div>

        {incident.adversarial_check?.status === "warning" && (
          <Notice>Reasons to doubt this diagnosis: {incident.adversarial_check.note}</Notice>
        )}

        <MetricsStrip metrics={incident.metrics} />
      </header>

      {error && <ErrorNotice error={error} onRetry={() => refresh().then(() => setError(null), setError)} />}

      <nav aria-label="Investigation progress" className="skeuo-panel rounded-xl p-3">
        <ol className="grid grid-cols-2 sm:grid-cols-5 gap-2 text-[11px]">
          {[
            { label: "1. Alert arrived", done: true },
            { label: "2. Clues gathered", done: (incident.tool_log?.length || 0) > 0, active: busy },
            { label: "3. Cause ranked", done: hasDiagnosis },
            { label: "4. Human review", done: incident.status === "confirmed" || incident.status === "rejected", active: incident.status === "diagnosed" },
            { label: "5. Safe fix", done: incident.proposed_action?.status === "approved" || incident.proposed_action?.status === "blocked" || incident.proposed_action?.status === "none", active: incident.proposed_action?.status === "pending" || incident.proposed_action?.status === "dry_run_ready" },
          ].map((step) => (
            <li
              key={step.label}
              className={`skeuo-well rounded-md px-2.5 py-1.5 flex items-center gap-2 font-mono ${
                step.done
                  ? "text-[#6ee7b7] border-[#2f855a]"
                  : step.active
                  ? "text-[#fde68a] border-[#d69e2e]"
                  : "text-[#9aa2b1]"
              }`}
            >
              <span
                className={`skeuo-led shrink-0 ${
                  step.done ? "bg-[#38a169]" : step.active ? "bg-[#d69e2e]" : "bg-[#47505f]"
                }`}
                aria-hidden="true"
              />
              <span className="truncate">{step.label}</span>
            </li>
          ))}
        </ol>
      </nav>

      <ServiceBlastRadius incident={incident} onSelectExhibit={selectExhibit} />

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <div className="lg:col-span-7 space-y-5 min-w-0">
          {!hasDiagnosis && log}

          {hasDiagnosis && (
            <section className="space-y-3" aria-labelledby="causes-heading">
              <PanelHeading
                title={<span id="causes-heading">Likely root causes</span>}
                hint="Supported = backed by real system proof · Hypothesis = AI guess without proof."
              />
              {incident.corrected_cause && (
                <div className="skeuo-well rounded-lg p-3 text-xs border border-[#a16207] text-[#fde68a]">
                  Reviewer correction: the actual cause was{" "}
                  <strong className="font-mono">
                    {incident.corrected_cause.service} ({incident.corrected_cause.cause_type})
                  </strong>
                  {incident.corrected_cause.summary ? `. ${incident.corrected_cause.summary}` : ""}
                </div>
              )}
              {incident.causes.map((cause) => (
                <CauseCard
                  key={cause.rank}
                  cause={cause}
                  letters={letters}
                  selectedExhibitId={selectedExhibitId}
                  onSelectExhibit={selectExhibit}
                  corrected={cause.rank === 1 && Boolean(incident.corrected_cause)}
                />
              ))}
            </section>
          )}

          {hasDiagnosis && (
            <section className="skeuo-panel rounded-xl p-4 sm:p-5 space-y-2.5" aria-labelledby="unknowns-heading">
              <PanelHeading
                title={<span id="unknowns-heading">What we still don&apos;t know</span>}
                hint="Gaps in the evidence. Missing data sources lower the confidence."
              />
              {incident.unknowns?.length ? (
                <ul className="skeuo-well rounded-lg p-3 space-y-1.5 text-xs text-[#fde68a] list-disc list-inside">
                  {incident.unknowns.map((u, idx) => (
                    <li key={idx}>{u}</li>
                  ))}
                </ul>
              ) : (
                <p className="skeuo-well rounded-lg p-3 text-xs text-[#98a0ad]">No open questions were reported.</p>
              )}
            </section>
          )}

          {incident.similar_incidents?.length > 0 && (
            <section className="skeuo-panel rounded-xl p-4 sm:p-5 space-y-2.5" aria-label="Operational memory">
              <PanelHeading
                title="Operational memory"
                hint="Past confirmed incidents on this service or metric."
              />
              <div className="skeuo-well rounded-lg p-3 space-y-2">
                {incident.similar_incidents.map((sim) => (
                  <div key={sim.id} className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div>
                      <Link href={`/incidents/${sim.id}`} className="font-mono text-[#60a5fa] hover:underline font-semibold">
                        {sim.id}
                      </Link>{" "}
                      <span className="font-mono text-[#eceef2]">
                        {sim.service} ({sim.cause_type})
                      </span>
                      <span className="text-[#9aa2b1]"> — {sim.summary}</span>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}

          <CaseCopilot
            incidentId={incident.id}
            letters={letters}
            selectedExhibitId={selectedExhibitId}
            onSelectExhibit={selectExhibit}
            disabled={!hasDiagnosis}
          />

          <ReviewBar
            key={`${incident.causes?.[0]?.service}-${incident.reviews?.length || 0}`}
            incident={incident}
            onSubmitReview={handleReview}
            submitting={reviewBusy}
          />

          <ActionGate
            key={incident.proposed_action?.id}
            action={incident.proposed_action}
            actionLog={incident.action_log}
            overruled={
              incident.status === "rejected" ? "rejected" : incident.status === "confirmed" && incident.corrected_cause ? "corrected" : null
            }
            onDryRun={withAction(dryRunAction)}
            onApprove={withAction(approveAction)}
            onBlock={withAction(blockAction)}
          />

          {hasDiagnosis && log}

          <Timeline
            items={incident.timeline}
            letters={letters}
            selectedExhibitId={selectedExhibitId}
            onSelectExhibit={selectExhibit}
          />
        </div>

        <aside ref={viewerRef} className="lg:col-span-5 lg:sticky lg:top-20 scroll-mt-20" aria-label="Exhibit viewer">
          <ExhibitViewer
            exhibit={exhibit}
            letter={letters.get(selectedExhibitId)}
            loading={exhibitLoading}
            error={exhibitError}
            onClose={selectedExhibitId ? () => loadExhibit(null) : undefined}
            letters={letters}
            selectedId={selectedExhibitId}
            onSelect={selectExhibit}
          />
        </aside>
      </div>
    </div>
  );
}
