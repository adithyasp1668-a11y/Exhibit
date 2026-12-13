"use client";

import { LoadingPanel, Overlay } from "@/components/Controls";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  approveAction,
  checkRecovery,
  blockAction,
  dryRunAction,
  getExhibit,
  getIncident,
  startInvestigation,
  streamInvestigation,
  submitReview,
} from "@/api";
import CaseAudit from "@/components/CaseAudit";
import ActionGate from "@/components/ActionGate";
import CaseCopilot from "@/components/CaseCopilot";
import CaseFileButton from "@/components/CaseFileButton";
import { claimEvidence } from "@/lib/findings.mjs";
import RankedCauses from "@/components/CauseCard";
import ExhibitViewer from "@/components/ExhibitViewer";
import { evidenceSources, evidenceIssue } from "@/lib/evidence.mjs";
import { watchCase } from "@/lib/recovery.mjs";
import { mergeActivity } from "@/lib/activity.mjs";
import InvestigationLog from "@/components/InvestigationLog";
import ReviewBar from "@/components/ReviewBar";
import ServiceBlastRadius from "@/components/ServiceBlastRadius";
import Timeline from "@/components/Timeline";
import { ErrorNotice, Notice, PanelHeading, SeverityBadge, StatusBadge } from "@/components/ui";
import { exhibitLetters, fmtDateTime } from "@/lib/format";

function MetricsStrip({ metrics }) {
  if (!metrics) return null;
  const items = [
    { k: "Run time", v: `${metrics.time_to_diagnosis_s}s` },
    { k: "Tokens", v: metrics.tokens_total?.toLocaleString("en-US") },
    { k: "Est. cost", v: `$${Number(metrics.cost_usd).toFixed(4)}` },
    { k: "Tools / retries", v: `${metrics.tool_calls} / ${metrics.retries}` },
    { k: "Attempts", v: metrics.attempts ? `${metrics.attempts} of ${metrics.max_attempts ?? 3}` : "1" },
    { k: "Model", v: metrics.model },
  ];
  return (
    <dl className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5 pt-3 border-t border-line">
      {items.map((m) => (
        <div key={m.k} className="ex-well rounded-md px-3 py-2 min-w-0">
          <dt className="text-label font-mono text-muted">{m.k}</dt>
          <dd className="text-xs font-mono font-semibold text-foreground mt-0.5 [overflow-wrap:anywhere]">{m.v}</dd>
        </div>
      ))}
    </dl>
  );
}

export default function InvestigationPage() {
  const { id } = useParams();
  return <CasePage key={id} id={id} />;
}

function CasePage({ id }) {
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

  const watcher = useRef(null);
  const generation = useRef(null);
  const pending = useRef(false);
  const selected = useRef(null);
  const [claimContext, setClaimContext] = useState(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const exhibitReq = useRef(0);

  const sources = useMemo(() => evidenceSources(incident?.tool_log), [incident?.tool_log]);
  const letters = useMemo(() => exhibitLetters(incident), [incident]);

  const loadExhibit = useCallback(async (exId, claim = null) => {
    selected.current = exId;
    setClaimContext(claim);
    const req = ++exhibitReq.current;
    setSelectedExhibitId(exId);
    setExhibitError(null);
    setExhibit(null);
    if (!exId) {
      setExhibitLoading(false);
      setDrawerOpen(false);
      return;
    }
    setExhibitLoading(true);
    try {
      const data = await getExhibit(exId);
      const issue = evidenceIssue(data, exId);
      if (issue) throw new Error(issue);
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
    (exId, claim = null) => {
      loadExhibit(exId, claim);
      if (exId && !window.matchMedia("(min-width: 1024px)").matches) setDrawerOpen(true);
    },
    [loadExhibit]
  );

  const applyCase = useCallback(data => {
    setIncident(data);
    if (data.status === "investigating") setError(null);
    if (selected.current && exhibitLetters(data).has(selected.current)) return;
    const first = claimEvidence(data.causes?.[0] ?? {}, evidenceSources(data.tool_log)).first;
    loadExhibit(first?.ids[0] ?? null, first);
  }, [loadExhibit]);

  const handleRun = useCallback(async () => {
    if (pending.current || !watcher.current) return;
    pending.current = true;
    const current = watcher.current;
    setError(null);
    setStarting(true);
    setStreamError(null);
    try {
      const updated = await startInvestigation(id);
      if (current !== watcher.current) return;
      setIncident(updated);
      loadExhibit(null);
      current.follow();
    } catch (err) {
      if (current !== watcher.current) return;
      if (err.status === 409 || err.unreachable || !err.status || err.status >= 500) {
        if (err.status !== 409) setError(new Error("Start request unconfirmed. Check the saved case before retrying."));
        await current.check();
      } else {
        setError(err);
      }
    } finally {
      pending.current = false;
      setStarting(false);
    }
  }, [id, loadExhibit]);

  const load = useCallback(async () => {
    const token = Symbol();
    generation.current = token;
    setLoading(true);
    setError(null);
    try {
      const data = await getIncident(id);
      if (token !== generation.current) return;
      applyCase(data);
      const url = new URL(window.location.href);
      const auto = url.searchParams.get("autorun") === "1";
      if (auto) {
        url.searchParams.delete("autorun");
        window.history.replaceState(null, "", url);
      }
      if (data.status === "investigating") watcher.current.follow();
      else if (auto && data.status === "new") await handleRun();
    } catch (err) {
      if (token === generation.current) setError(err);
    } finally {
      if (token === generation.current) setLoading(false);
    }
  }, [id, applyCase, handleRun]);

  useEffect(() => {
    const current = watchCase({
      id, read: getIncident, subscribe: streamInvestigation, snapshot: applyCase,
      activity(event) {
        setIncident(prev => {
          if (prev?.id !== id) return prev;
          const tool_log = mergeActivity(prev.tool_log, event);
          return tool_log === prev.tool_log ? prev : { ...prev, tool_log };
        });
      },
      connection(live, message) {
        setStreaming(live);
        setStreamError(message);
      },
    });
    watcher.current = current;
    // eslint-disable-next-line react-hooks/set-state-in-effect
    load();
    return () => {
      generation.current = null;
      current.stop();
      watcher.current = null;
    };
  }, [id, load, applyCase]);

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
    try {
      const action = await fn(id, ...args);
      setIncident(prev => ({ ...prev, proposed_action: action }));
    } catch (err) {
      // A failed second dry run can invalidate a previously passing result.
      if (fn === dryRunAction) setIncident(prev => ({
        ...prev, proposed_action: { ...prev.proposed_action, status: "pending", dry_run_output: null },
      }));
      throw err;
    } finally {
      await watcher.current?.check();
    }

  };

  if (loading && !incident) {
    return (
      <LoadingPanel>Loading case file {id}…</LoadingPanel>
    );
  }

  if (error && !incident) {
    return (
      <div className="space-y-3">
        <ErrorNotice error={error} onRetry={load} />
        <Link href="/incidents" className="ex-btn px-3 py-1.5 rounded text-xs">
          Back to inbox
        </Link>
      </div>
    );
  }

  if (!incident) return null;

  const busy = streaming || starting || !!streamError || incident.status === "investigating";
  const hasDiagnosis = incident.causes?.length > 0;
  const runLabel = streamError ? "Awaiting status" : busy ? "Investigating…" : incident.status === "failed" ? "Retry investigation" : hasDiagnosis ? "Rerun investigation" : "Start investigation";

  const viewer = (
    <ExhibitViewer
      key={selectedExhibitId}
      source={sources.get(selectedExhibitId)}
      onRetry={() => loadExhibit(selectedExhibitId, claimContext)}
      exhibit={exhibit}
      claim={claimContext}
      letter={letters.get(selectedExhibitId)}
      loading={exhibitLoading}
      error={exhibitError}
      onClose={selectedExhibitId ? () => loadExhibit(null) : undefined}
      letters={letters}
      selectedId={selectedExhibitId}
      onSelect={id => selectExhibit(id, claimContext?.ids?.includes(id) ? claimContext : null)}
    />
  );

  const log = (
    <InvestigationLog
      entries={incident.tool_log}
      streaming={streaming}
      starting={starting}
      status={incident.status}
      metrics={incident.metrics}
      letters={letters}
      selectedExhibitId={selectedExhibitId}
      onSelectExhibit={exId => {
        loadExhibit(exId);
        setDrawerOpen(true);
      }}
      error={incident.error}
    />
  );

  return (
    <div className="ex-route space-y-6">
      {/* Alert header */}
      <header className="ex-panel rounded-xl p-4 sm:p-5 space-y-3">
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={incident.status} />
            <SeverityBadge severity={incident.severity} />
            {incident.data_source === "simulated" && (
              <span
                className="ex-badge px-2 py-0.5 rounded text-label font-mono uppercase border bg-well border-[#a16207] text-warning"
                title="The telemetry in this case file comes from the local cluster simulator, not a real cluster"
              >
                Simulated telemetry
              </span>
            )}
            {incident.runbook_used && (
              <span className="ex-badge px-2 py-0.5 rounded text-label font-mono border bg-[#162032] border-accent text-ice">
                {incident.runbook_used}
              </span>
            )}
            {incident.adversarial_check && (
              <span
                className={`ex-badge px-2 py-0.5 rounded text-label font-mono border ${
                  incident.adversarial_check.status === "passed"
                    ? "bg-[#122b20] border-positive text-positive"
                    : "bg-[#2b2012] border-warning text-warning"
                }`}
                title={incident.adversarial_check.note}
              >
                {incident.adversarial_check.status === "passed"
                  ? "Leading cause: no conflict found"
                  : "Adversarial check: warning"}
              </span>
            )}
            <span className="text-caption font-mono text-muted">fired {fmtDateTime(incident.firing_time)}</span>
          </div>
          <h1 className="text-xl sm:text-2xl font-semibold text-foreground tracking-tight [overflow-wrap:anywhere]">{incident.summary}</h1>
          <dl className="flex flex-wrap gap-x-5 gap-y-1 text-xs font-mono text-muted">
            <div>
              <dt className="inline">alert </dt>
              <dd className="inline text-foreground">{incident.alert_name}</dd>
            </div>
            <div>
              <dt className="inline">service </dt>
              <dd className="inline text-foreground">{incident.service}</dd>
            </div>
            <div>
              <dt className="inline">metric </dt>
              <dd className="inline text-foreground break-all">{incident.metric}</dd>
            </div>
            <div>
              <dt className="inline">threshold </dt>
              <dd className="inline text-warning">{incident.threshold}</dd>
            </div>
            <div>
              <dt className="inline">observed </dt>
              <dd className="inline text-[#f87171] font-semibold">{incident.observed_value}</dd>
            </div>
          </dl>
        </div>

        {incident.adversarial_check?.status === "warning" && (
          <Notice>Leading cause review: {incident.adversarial_check.note}</Notice>
        )}

        {hasDiagnosis && !busy && incident.status !== "failed" && (
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg border border-accent/40 bg-accent/10 px-3 py-2.5 text-sm">
            <span className="text-ice font-medium">{incident.corrected_cause ? "Reviewer correction" : incident.status === "rejected" ? "Rejected suggestion" : "Leading hypothesis"}</span>
            <strong className="font-mono break-all">{(incident.corrected_cause || incident.causes[0]).service}</strong>
            <span className="text-copy">{(incident.corrected_cause || incident.causes[0]).cause_type?.replaceAll("_", " ")}</span>
            {!incident.corrected_cause && <span className="sm:ml-auto font-mono text-xs text-ice">{Math.round(incident.causes[0].confidence * 100)}% model confidence</span>}
          </div>
        )}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-3">
          <span className="hidden lg:inline font-mono text-label uppercase tracking-wider text-muted">Case actions</span>
          <div className="flex flex-wrap items-start gap-2">
            {hasDiagnosis && <a href="#findings" className="ex-btn ex-btn-primary px-3 py-1.5 rounded-md text-xs">View findings</a>}
            <a href="#activity" className="ex-btn px-3 py-1.5 rounded-md text-xs">View activity</a>
            <CaseFileButton incident={incident} letters={letters} />
            <button
              type="button"
              disabled={busy}
              onClick={handleRun}
              className={`ex-btn ${hasDiagnosis ? "" : "ex-btn-primary"} px-3.5 py-1.5 rounded-md text-xs font-semibold`}
            >
              {runLabel}
            </button>
          </div>
        </div>

        <MetricsStrip metrics={incident.metrics} />
      </header>

      {error && <ErrorNotice error={error} onRetry={() => { setError(null); watcher.current?.check(); }} />}
      {streamError && (
        <div role="status" className="ex-panel rounded-xl p-4 flex flex-wrap gap-3 items-center justify-between text-sm">
          <p className="text-warning">{streamError}</p>
          <button type="button" onClick={() => watcher.current?.check()} className="ex-btn px-3 py-2 rounded-md text-xs">
            Check status
          </button>
        </div>
      )}
      {!streamError && incident.status === "failed" && (
        <Notice>
          Investigation failed. {letters.size ? "Inspect the saved exhibits below before retrying." : "No exhibits were saved."}
          {" "}Retrying starts a new run and replaces the current activity log.
        </Notice>
      )}

      <nav aria-label="Investigation progress" className="ex-panel rounded-xl p-3">
        <ol className="grid grid-cols-2 sm:grid-cols-5 gap-2 text-caption">
          {[
            { label: "1. Alert arrived", done: true },
            { label: "2. Evidence", done: !busy && incident.tool_log?.some(t => t.exhibits?.length), active: busy && !streamError },
            { label: "3. Cause ranked", done: hasDiagnosis },
            { label: "4. Human review", done: incident.status === "confirmed" || incident.status === "rejected", active: incident.status === "diagnosed" },
            { label: incident.proposed_action?.status === "none" ? "5. No action" : "5. Action", done: incident.proposed_action?.status === "approved" || incident.proposed_action?.status === "blocked", active: incident.status === "confirmed" && !incident.corrected_cause && ["pending", "dry_run_ready"].includes(incident.proposed_action?.status) },
          ].map((step) => (
            <li
              key={step.label}
              className={`ex-well rounded-md px-2.5 py-1.5 flex items-center gap-2 font-mono ${
                step.done
                  ? "text-positive border-[#2f855a]"
                  : step.active
                  ? "text-warning border-[#d69e2e]"
                  : "text-muted"
              }`}
            >
              <span
                className={`ex-led shrink-0 ${
                  step.done ? "bg-[#38a169]" : step.active ? "bg-[#d69e2e]" : "bg-[#47505f]"
                }`}
                aria-hidden="true"
              />
              <span>{step.label}</span>
            </li>
          ))}
        </ol>
      </nav>

      {!hasDiagnosis && log}
      {incident.inconclusive && <Notice>Inconclusive investigation · These are tentative explanations. No action was proposed. Check missing or conflicting evidence before reviewing.</Notice>}
      <ServiceBlastRadius key={incident.id} incident={incident} onSelectExhibit={exId => {
        loadExhibit(exId);
        setDrawerOpen(true);
      }} />

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <div className="lg:col-span-7 space-y-5 min-w-0">


          {hasDiagnosis && (
            <section id="findings" tabIndex={-1} className="space-y-3 scroll-mt-24" aria-labelledby="causes-heading">
              <PanelHeading
                title={<span id="causes-heading">Ranked causes</span>}
                hint="Choose a cause to inspect its claims. A citation links to an exhibit. Check whether the evidence supports the claim."
              />
              {incident.corrected_cause && (
                <div className="ex-well rounded-lg p-3 text-xs border border-[#a16207] text-warning">
                  Reviewer identified{" "}
                  <strong className="font-mono">
                    {incident.corrected_cause.service} ({incident.corrected_cause.cause_type})
                  </strong>
                  {incident.corrected_cause.summary ? `. ${incident.corrected_cause.summary}` : ""}
                </div>
              )}
              <RankedCauses key={incident.id} incident={incident} letters={letters}
                selectedId={selectedExhibitId} context={claimContext}
                onPreview={loadExhibit} onInspect={selectExhibit} />
            </section>
          )}

          {incident.similar_incidents?.length > 0 && (
            <section className="ex-panel rounded-xl p-4 sm:p-5 space-y-2.5" aria-label="Operational memory">
              <PanelHeading
                title="Operational memory"
                hint="Past confirmed incidents on this service or metric."
              />
              <div className="ex-well rounded-lg p-3 space-y-2">
                {incident.similar_incidents.map((sim) => (
                  <div key={sim.id} className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div>
                      <Link href={`/incidents/${sim.id}`} className="font-mono text-ice hover:underline font-semibold">
                        {sim.id}
                      </Link>{" "}
                      <span className="font-mono text-foreground">
                        {sim.service} ({sim.cause_type})
                      </span>
                      <span className="text-muted"> — {sim.summary}</span>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}

          <CaseCopilot
            key={incident.id + ":" + Array.from(sources.keys()).join(",") + ":" + incident.status}
            sources={sources}
            incidentId={incident.id}
            letters={letters}
            selectedExhibitId={selectedExhibitId}
            onSelectExhibit={selectExhibit}
            disabled={!hasDiagnosis || busy || !sources.size}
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
            simulated={incident.data_source === "simulated"}
            disabled={busy || reviewBusy}
            actionLog={incident.action_log}
            overruled={
              incident.status === "rejected" ? "rejected" : incident.status === "confirmed" && incident.corrected_cause ? "corrected" : null
            }
            onDryRun={withAction(dryRunAction)}
            onApprove={withAction(approveAction)}
            onRecovery={withAction(checkRecovery)}
            onBlock={withAction(blockAction)}
          />

          <CaseAudit id={incident.id} key={[incident.status, incident.reviews?.length, incident.action_log?.length].join("-")} />
          {hasDiagnosis && log}

          <Timeline
            key={incident.id} incident={incident} context={claimContext}
            letters={letters}
            selectedExhibitId={selectedExhibitId}
            onSelectExhibit={selectExhibit}
          />
        </div>

        {drawerOpen ? (
          <Overlay drawer label="Case evidence" onDismiss={() => loadExhibit(null)}>
            {viewer}
          </Overlay>
        ) : (
          <aside className="hidden lg:block lg:col-span-5 lg:sticky lg:top-20" aria-label="Exhibit viewer">
            {viewer}
          </aside>
        )}
      </div>
    </div>
  );
}
