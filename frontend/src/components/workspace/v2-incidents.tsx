"use client";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";
import {
  Activity,
  CircleAlert,
  FileSearch,
  HeartPulse,
  RotateCw,
  ShieldCheck,
} from "lucide-react";
import { Problem, SignInFirst, Tag } from "@/components/live/bits";
import { useAction, useLoad, useSignIn } from "@/components/live/provider";
import { formatUtcTimestamp } from "@/lib/format";
import { v2Api } from "@/lib/v2/client";
import {
  BUSINESS_STATE_LABEL,
  canCloseIncident,
  canReviewIncident,
  describeChange,
  INVESTIGATION_LABEL,
  RISK_LABEL,
  SERVICE_STATE_LABEL,
  shortRev,
} from "@/lib/v2/helpers";
import type {
  V2AuditItem,
  V2Evidence,
  V2Incident,
  V2IncidentDetail,
  V2ReviewDecision,
} from "@/lib/v2/types";
import { STATE as TX_STATE } from "@/lib/workflows";
import { Blank, Heading, Metrics, Panel } from "./common";
import { V2PlansPanel } from "./v2-plans";

function EvidenceList({
  evidence,
  highlightedId,
}: {
  evidence: V2Evidence[];
  highlightedId: string;
}) {
  if (!evidence.length) {
    return (
      <p className="quiet-note">
        No retained events or observations are attached to this incident yet.
      </p>
    );
  }
  return (
    <ul className="records">
      {evidence.map((item) => {
        const active = item.evidence_id === highlightedId;
        const configEntries = Object.entries(item.config);
        return (
          <li
            key={item.evidence_id}
            id={`v2-ev-${item.evidence_id}`}
            className="record"
            style={
              active
                ? {
                    outline: "2px solid var(--primary)",
                    outlineOffset: 4,
                    borderRadius: 6,
                    padding: 12,
                  }
                : { padding: "12px 4px" }
            }
          >
            <header>
              <div>
                <h3>
                  <code>{item.evidence_id}</code>
                </h3>
                <p className="record-note">
                  {item.kind} · source <strong>{item.source}</strong>
                  {item.service ? ` · service ${item.service}` : ""}
                </p>
              </div>
              <div className="start">
                <Tag tone={item.stale ? "wait" : "good"}>
                  {item.stale ? "Stale" : "Fresh"}
                </Tag>
                {item.healthy !== null && (
                  <Tag tone={item.healthy ? "good" : "bad"}>
                    {item.healthy ? "Healthy" : "Failing"}
                  </Tag>
                )}
              </div>
            </header>
            <p>{item.summary}</p>
            <dl className="facts">
              <div>
                <dt>Observed (UTC)</dt>
                <dd>
                  <time dateTime={item.observed_at}>
                    {formatUtcTimestamp(item.observed_at)}
                  </time>
                </dd>
              </div>
              {item.deployed_sha && (
                <div>
                  <dt>Deployed revision</dt>
                  <dd>
                    <code>{shortRev(item.deployed_sha)}</code>
                  </dd>
                </div>
              )}
              {item.evidence_ref && (
                <div>
                  <dt>External ref</dt>
                  <dd>
                    <code>{item.evidence_ref}</code>
                  </dd>
                </div>
              )}
            </dl>
            {item.probe && (
              <p className="quiet-note">
                Probe: <code>{item.probe.check}</code> on{" "}
                <code>{item.probe.dependency}</code>
                {item.probe.value !== null ? ` = ${item.probe.value}` : ""}
                {item.probe.trace_id ? (
                  <>
                    {" "}
                    · trace <code>{item.probe.trace_id}</code>
                  </>
                ) : null}
              </p>
            )}
            {configEntries.length > 0 && (
              <div className="record-lines">
                {configEntries.map(([key, value]) => (
                  <code key={key}>
                    {key}={value}
                  </code>
                ))}
              </div>
            )}
          </li>
        );
      })}
    </ul>
  );
}

function ReviewIncidentForm({
  detail,
  onDone,
}: {
  detail: V2IncidentDetail;
  onDone: () => void;
}) {
  const { reviewer } = useSignIn();
  const { busy, error, run } = useAction();
  const gate = canReviewIncident(detail, reviewer);
  const hasFindings = Boolean(detail.report?.findings.length);

  const [decision, setDecision] = useState<V2ReviewDecision>(
    hasFindings ? "accept" : "correct",
  );
  const [reason, setReason] = useState("");
  const [service, setService] = useState(
    detail.report?.findings[0]?.service ?? "",
  );
  const [summary, setSummary] = useState("");
  const [evidenceIds, setEvidenceIds] = useState<string[]>([]);

  if (!reviewer) {
    return (
      <SignInFirst>
        Sign in as a reviewer to accept, correct, or reject the diagnosis.
      </SignInFirst>
    );
  }
  if (!gate.allowed) {
    return <p className="quiet-note">{gate.reason}</p>;
  }

  const toggle = (evidenceId: string) => {
    setEvidenceIds((curr) =>
      curr.includes(evidenceId)
        ? curr.filter((item) => item !== evidenceId)
        : [...curr, evidenceId],
    );
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void run("review", async () => {
      await v2Api.reviewIncident(detail.incident_id, {
        decision,
        reason: reason.trim(),
        cause:
          decision === "correct"
            ? {
                service: service.trim(),
                summary: summary.trim(),
                evidence_ids: evidenceIds,
              }
            : null,
      });
      setReason("");
      onDone();
    });
  };

  const needsCause = decision === "correct";
  const validCause =
    !needsCause ||
    (service.trim().length > 0 &&
      summary.trim().length >= 5 &&
      evidenceIds.length > 0);

  return (
    <form className="stack" onSubmit={submit}>
      <div className="choice" role="group" aria-label="Diagnosis decision">
        <button
          type="button"
          disabled={!hasFindings}
          aria-pressed={decision === "accept"}
          onClick={() => setDecision("accept")}
        >
          Accept #1 finding
        </button>
        <button
          type="button"
          aria-pressed={decision === "correct"}
          onClick={() => setDecision("correct")}
        >
          Correct cause
        </button>
        <button
          type="button"
          aria-pressed={decision === "reject"}
          onClick={() => setDecision("reject")}
        >
          Reject findings
        </button>
      </div>
      {!hasFindings && (
        <p className="quiet-note">
          There is no finding to accept. Provide the cause via &ldquo;Correct
          cause&rdquo; or reject.
        </p>
      )}
      {needsCause && (
        <>
          <div className="field-pair">
            <label className="field">
              Root-cause service slug
              <input
                type="text"
                required
                placeholder="catalog"
                value={service}
                onChange={(event) => setService(event.target.value)}
              />
            </label>
            <label className="field">
              Corrected summary (5–500 chars)
              <input
                type="text"
                required
                minLength={5}
                maxLength={500}
                placeholder="Explain the verified root cause"
                value={summary}
                onChange={(event) => setSummary(event.target.value)}
              />
            </label>
          </div>
          <fieldset className="evidence-picks">
            <legend>Evidence citations ({evidenceIds.length} selected)</legend>
            {detail.evidence.map((item) => (
              <label key={item.evidence_id}>
                <input
                  type="checkbox"
                  checked={evidenceIds.includes(item.evidence_id)}
                  onChange={() => toggle(item.evidence_id)}
                />
                <span>
                  <code>{item.evidence_id}</code> — {item.summary}
                </span>
              </label>
            ))}
          </fieldset>
        </>
      )}
      <label className="field">
        Review reason (5–400 characters)
        <input
          type="text"
          required
          minLength={5}
          maxLength={400}
          placeholder="Why you accepted, corrected, or rejected this diagnosis"
          value={reason}
          onChange={(event) => setReason(event.target.value)}
        />
      </label>
      <Problem>{error}</Problem>
      <button
        type="submit"
        className="control strong"
        disabled={Boolean(busy) || reason.trim().length < 5 || !validCause}
      >
        {busy === "review" ? "Submitting…" : "Save diagnosis review"}
      </button>
    </form>
  );
}

function CloseIncidentForm({
  detail,
  onDone,
}: {
  detail: V2IncidentDetail;
  onDone: () => void;
}) {
  const { reviewer } = useSignIn();
  const { busy, error, run } = useAction();
  const [reason, setReason] = useState("");
  const gate = canCloseIncident(detail, reviewer);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void run("close", async () => {
      await v2Api.closeIncident(detail.incident_id, { reason: reason.trim() });
      setReason("");
      onDone();
    });
  };

  return (
    <div className="stack">
      <ul className="plain-list">
        {detail.close_checks.map((check) => (
          <li key={check.check}>
            <Tag tone={check.ok ? "good" : "bad"}>
              {check.ok ? "Pass" : "Blocking"}
            </Tag>
            <span>
              <strong>{check.check}</strong>: {check.detail}
            </span>
          </li>
        ))}
      </ul>
      {detail.status === "closed" ? (
        <p className="quiet-note">
          Closed at {formatUtcTimestamp(detail.closed_at ?? detail.updated_at)} UTC.
        </p>
      ) : gate.allowed ? (
        <form className="stack" onSubmit={submit}>
          <label className="field">
            Closing reason (5–400 characters)
            <input
              type="text"
              required
              minLength={5}
              maxLength={400}
              placeholder="All affected transactions settled and service healthy"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
            />
          </label>
          <Problem>{error}</Problem>
          <button
            type="submit"
            className="control strong"
            disabled={Boolean(busy) || reason.trim().length < 5}
          >
            {busy === "close" ? "Closing…" : "Close incident"}
          </button>
        </form>
      ) : (
        <p className="quiet-note">{gate.reason}</p>
      )}
    </div>
  );
}

function AuditTrail({ items }: { items: V2AuditItem[] }) {
  if (!items.length) {
    return <p className="quiet-note">No audit entries recorded yet.</p>;
  }
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th>Time (UTC)</th>
            <th>Actor</th>
            <th>Kind</th>
            <th>Result</th>
            <th>Reason</th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.id}>
              <td>
                <time dateTime={item.occurred_at}>
                  {formatUtcTimestamp(item.occurred_at)}
                </time>
              </td>
              <td>
                {item.actor}
                <p className="quiet-note">{item.actor_type}</p>
              </td>
              <td>{item.kind}</td>
              <td>
                <Tag
                  tone={
                    item.result === "verified" ||
                    item.result === "approved" ||
                    item.result === "accepted" ||
                    item.result === "closed"
                      ? "good"
                      : item.result === "refused" ||
                          item.result === "rejected" ||
                          item.result === "failed" ||
                          item.result === "not_applied" ||
                          item.result === "not_recovered"
                        ? "bad"
                        : "quiet"
                  }
                >
                  {item.result}
                </Tag>
              </td>
              <td>
                {item.reason || "—"}
                {item.plan_id && (
                  <p className="quiet-note">
                    Plan <code>{item.plan_id.slice(0, 8)}</code>
                  </p>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function IncidentDetailView({
  incidentId,
  onBack,
  onListRefresh,
}: {
  incidentId: string;
  onBack: () => void;
  onListRefresh: () => void;
}) {
  const [highlightedEvidence, setHighlightedEvidence] = useState("");
  const detailLoad = useLoad(incidentId, () => v2Api.incident(incidentId));
  const auditLoad = useLoad(`audit:${incidentId}`, () =>
    v2Api.audit({ incidentId, limit: 100 }),
  );
  const environment = (detailLoad.data ?? detailLoad.last)?.environment ?? null;
  const policyLoad = useLoad(environment ? `policy:${environment}` : null, () =>
    v2Api.policy(environment!),
  );

  const detail = detailLoad.data ?? detailLoad.last;
  const isActive =
    detail?.investigation.status === "running" ||
    detail?.investigation.status === "waiting" ||
    detail?.plans.some(
      (plan) => plan.state === "executing" || plan.state === "applied",
    );

  const reloadAll = () => {
    detailLoad.reload();
    auditLoad.reload();
    policyLoad.reload();
    onListRefresh();
  };

  useEffect(() => {
    const timer = setInterval(
      () => {
        detailLoad.reload();
        auditLoad.reload();
        policyLoad.reload();
      },
      isActive ? 5_000 : 15_000,
    );
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [incidentId, isActive]);

  const jumpToEvidence = (evidenceId: string) => {
    setHighlightedEvidence(evidenceId);
    const el = document.getElementById(`v2-ev-${evidenceId}`);
    el?.scrollIntoView({ behavior: "smooth", block: "center" });
  };

  if (!detail && detailLoad.loading) {
    return (
      <p className="quiet-note" role="status">
        Loading incident…
      </p>
    );
  }
  if (!detail) {
    return (
      <Panel
        title="Incident unavailable"
        action={
          <button className="control" onClick={onBack}>
            Back to list
          </button>
        }
      >
        <Problem>{detailLoad.error}</Problem>
      </Panel>
    );
  }

  const [invTone, invLabel] = INVESTIGATION_LABEL[detail.investigation.status];
  const [svcTone, svcLabel] = SERVICE_STATE_LABEL[detail.service_state];
  const [bizTone, bizLabel] = BUSINESS_STATE_LABEL[detail.business_state];
  const report = detail.report;
  const suggestedDiff = report?.proposed_change
    ? describeChange(report.proposed_change)
    : null;

  return (
    <div className="stack" style={{ width: "100%" }}>
      <div className="case-line" style={{ width: "100%" }}>
        <button className="text-link" onClick={onBack}>
          ← All V2 incidents
        </button>
        <code>{detail.incident_id}</code>
        <Tag tone="quiet">env: {detail.environment}</Tag>
        <Tag tone={detail.status === "closed" ? "good" : "act"}>
          {detail.status === "closed" ? "Closed" : "Open"}
        </Tag>
        <button className="control" onClick={reloadAll}>
          <RotateCw size={14} /> Refresh
        </button>
      </div>

      {detailLoad.error && (
        <Problem>
          {detailLoad.error} Showing the last incident snapshot received.
        </Problem>
      )}

      <Metrics
        items={[
          {
            label: "Investigation",
            value: invLabel,
            note: detail.investigation.detail || "Single bounded run per incident.",
            icon: FileSearch,
          },
          {
            label: "Service state",
            value: svcLabel,
            note: "From freshest request check.",
            icon: Activity,
          },
          {
            label: "Customer impact",
            value: `${detail.unresolved} / ${detail.affected}`,
            note: bizLabel,
            icon: HeartPulse,
          },
          {
            label: "Plans",
            value: detail.plans.length,
            note: "Isolated tests precede approval.",
            icon: ShieldCheck,
          },
        ]}
      />

      <Panel
        title={detail.title}
        action={
          <div className="start">
            <Tag tone={invTone}>{invLabel}</Tag>
            <Tag tone={svcTone}>{svcLabel}</Tag>
            <Tag tone={bizTone}>{bizLabel}</Tag>
          </div>
        }
      >
        <div className="case-body">
          <dl className="facts">
            <div>
              <dt>Workflow</dt>
              <dd>{detail.workflow}</dd>
            </div>
            <div>
              <dt>Step</dt>
              <dd>{detail.step}</dd>
            </div>
            <div>
              <dt>Problem</dt>
              <dd>{detail.problem.replaceAll("_", " ")}</dd>
            </div>
            <div>
              <dt>Opened (UTC)</dt>
              <dd>
                <time dateTime={detail.opened_at}>
                  {formatUtcTimestamp(detail.opened_at)}
                </time>
              </dd>
            </div>
            <div>
              <dt>Updated (UTC)</dt>
              <dd>
                <time dateTime={detail.updated_at}>
                  {formatUtcTimestamp(detail.updated_at)}
                </time>
              </dd>
            </div>
          </dl>
        </div>
      </Panel>

      {/* Findings, confidence transparency, missing evidence, suggested change */}
      <Panel
        title="Investigation findings"
        action={
          report && (
            <Tag tone={RISK_LABEL[report.risk][0]}>
              {RISK_LABEL[report.risk][1]}
            </Tag>
          )
        }
      >
        <div className="case-body">
          {!report ? (
            <p className="quiet-note">
              {detail.investigation.detail ||
                "No investigation report is available yet."}
            </p>
          ) : (
            <>
              <div className="decision">
                <strong>
                  Confidence: Not supplied by V2 contract
                </strong>
                <small>
                  Model: {report.model ?? "Local rules / not specified"} ·
                  Backend returns <code>uncertainty</code>, <code>risk</code>,
                  supporting/conflicting citations, and missing evidence gaps
                  instead of a numeric confidence score.
                </small>
              </div>

              {report.findings.length === 0 ? (
                <Blank icon={CircleAlert} title="No supported finding">
                  The evidence was not sufficient to name a root cause. Inspect
                  missing evidence below or supply a human correction.
                </Blank>
              ) : (
                report.findings.map((finding, index) => (
                  <article
                    key={`${finding.service}-${index}`}
                    className="cause"
                    data-lead={index === 0 || undefined}
                  >
                    <header>
                      <h3>
                        #{index + 1} · {finding.service}
                      </h3>
                      <span>
                        {finding.supporting_ids.length} supporting ·{" "}
                        {finding.conflicting_ids.length} conflicting
                      </span>
                    </header>
                    <p>{finding.summary}</p>
                    {finding.uncertainty && (
                      <p className="quiet-note" style={{ marginTop: 6 }}>
                        Uncertainty: {finding.uncertainty}
                      </p>
                    )}
                    <div className="chips">
                      {finding.supporting_ids.map((id) => (
                        <button
                          key={id}
                          type="button"
                          onClick={() => jumpToEvidence(id)}
                        >
                          + {id}
                        </button>
                      ))}
                      {finding.conflicting_ids.map((id) => (
                        <button
                          key={id}
                          type="button"
                          onClick={() => jumpToEvidence(id)}
                        >
                          ! {id}
                        </button>
                      ))}
                    </div>
                  </article>
                ))
              )}

              {report.gaps.length > 0 && (
                <section>
                  <h2>Missing evidence</h2>
                  <ul className="plain-list">
                    {report.gaps.map((gap) => (
                      <li key={gap}>
                        <Tag tone="wait">Missing</Tag>
                        <span>{gap}</span>
                      </li>
                    ))}
                  </ul>
                </section>
              )}

              {report.proposed_change && suggestedDiff && (
                <section>
                  <h2>Suggested change (not yet proposed)</h2>
                  <p className="quiet-note" style={{ marginBottom: 8 }}>
                    Suggestions from the investigation never run automatically.
                    An operator must propose a plan below so it runs isolated
                    tests first.
                  </p>
                  <div className="trial">
                    <strong>
                      {suggestedDiff.kindLabel}:{" "}
                      <code>{suggestedDiff.target}</code>
                    </strong>
                    <div className="record-lines">
                      <div>
                        <small>Before</small>
                        <code className="was">{suggestedDiff.before}</code>
                      </div>
                      <div>
                        <small>After</small>
                        <code className="now">{suggestedDiff.after}</code>
                      </div>
                    </div>
                  </div>
                </section>
              )}
            </>
          )}
        </div>
      </Panel>

      {/* Human Diagnosis Review */}
      <Panel title="Human diagnosis review">
        <div className="case-body">
          {detail.review && (
            <div className="decision">
              <strong>
                Current decision: {detail.review.decision} by{" "}
                {detail.review.reviewed_by}
              </strong>
              <span>{detail.review.reason}</span>
              {detail.review.cause && (
                <small>
                  Cause: <strong>{detail.review.cause.service}</strong> —{" "}
                  {detail.review.cause.summary}
                </small>
              )}
              <small>{formatUtcTimestamp(detail.review.reviewed_at)} UTC</small>
            </div>
          )}
          <ReviewIncidentForm detail={detail} onDone={reloadAll} />
        </div>
      </Panel>

      {/* Recovery Plans */}
      <V2PlansPanel
        incident={detail}
        policy={policyLoad.data ?? policyLoad.last ?? null}
        policyError={policyLoad.error}
        onUpdated={reloadAll}
        onSelectEvidence={jumpToEvidence}
      />

      {/* Evidence */}
      <Panel title={`Evidence (${detail.evidence.length})`}>
        <div className="case-body">
          <EvidenceList
            evidence={detail.evidence}
            highlightedId={highlightedEvidence}
          />
        </div>
      </Panel>

      {/* Affected Transactions */}
      <Panel title={`Affected transactions (${detail.transactions.length})`}>
        {detail.transactions.length === 0 ? (
          <p className="quiet-note">No affected transactions linked.</p>
        ) : (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Transaction</th>
                  <th>Workflow</th>
                  <th>Status</th>
                  <th>Reason</th>
                </tr>
              </thead>
              <tbody>
                {detail.transactions.map((tx) => (
                  <tr key={`${tx.workflow}/${tx.transaction_id}`}>
                    <td>
                      <Link className="text-link" href="/workflows">
                        {tx.transaction_id}
                      </Link>
                    </td>
                    <td>
                      {tx.workflow} v{tx.workflow_version}
                    </td>
                    <td>
                      <Tag tone={TX_STATE[tx.state][0]}>
                        {TX_STATE[tx.state][1]}
                      </Tag>
                    </td>
                    <td>{tx.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      {/* Close incident */}
      <Panel title="Close incident">
        <div className="case-body">
          <CloseIncidentForm detail={detail} onDone={reloadAll} />
        </div>
      </Panel>

      {/* Audit Trail */}
      <Panel title="Immutable audit trail">
        {auditLoad.error ? (
          <Problem>{auditLoad.error}</Problem>
        ) : auditLoad.data ? (
          <AuditTrail items={auditLoad.data.items} />
        ) : (
          <p className="quiet-note">Loading audit trail…</p>
        )}
      </Panel>
    </div>
  );
}

export function V2Incidents() {
  const { reviewer } = useSignIn();
  const router = useRouter();
  const searchParams = useSearchParams();
  const selectedId = searchParams.get("incident");
  const [statusFilter, setStatusFilter] = useState<"all" | "open" | "closed">("all");
  const [envFilter, setEnvFilter] = useState("");

  const listLoad = useLoad(
    reviewer ? `${reviewer.name}:${statusFilter}:${envFilter}` : null,
    () =>
      v2Api.incidents({
        status: statusFilter === "all" ? undefined : statusFilter,
        environment: envFilter.trim() || undefined,
        limit: 100,
      }),
  );

  useEffect(() => {
    if (!reviewer) return;
    const timer = setInterval(listLoad.reload, 12_000);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reviewer]);

  const data = listLoad.data ?? listLoad.last;
  const items: V2Incident[] = data?.items ?? [];

  const selectIncident = (incidentId: string) => {
    router.push(`/v2-incidents?incident=${encodeURIComponent(incidentId)}`);
  };

  return (
    <>
      <Heading
        title="V2 Incidents"
        description="Inspect multi-step workflow failures, cited findings, missing evidence, human reviews, and policy-gated recovery plans."
      >
        <Link className="control" href="/workflows">
          Workflows
        </Link>
      </Heading>

      {!reviewer ? (
        <SignInFirst>
          Sign in to inspect your workspace&apos;s V2 incidents and recovery plans.
        </SignInFirst>
      ) : selectedId ? (
        <IncidentDetailView
          incidentId={selectedId}
          onBack={() => router.push("/v2-incidents")}
          onListRefresh={listLoad.reload}
        />
      ) : (
        <>
          <Problem>
            {listLoad.error && data
              ? `${listLoad.error} Showing the last incidents received.`
              : listLoad.error}
          </Problem>

          <Panel
            title="Incidents"
            action={
              <div className="start">
                {data && (
                  <span className="quiet-note">
                    Workspace {data.workspace} · {data.total} recorded
                  </span>
                )}
                <button className="control" onClick={listLoad.reload}>
                  <RotateCw size={14} /> Refresh
                </button>
              </div>
            }
          >
            <div className="filter-row">
              <select
                aria-label="Incident status"
                value={statusFilter}
                onChange={(event) =>
                  setStatusFilter(event.target.value as "all" | "open" | "closed")
                }
              >
                <option value="all">Any status</option>
                <option value="open">Open</option>
                <option value="closed">Closed</option>
              </select>
              <input
                aria-label="Environment filter"
                placeholder="Environment (optional)"
                value={envFilter}
                onChange={(event) => setEnvFilter(event.target.value)}
              />
            </div>

            {!data && listLoad.loading ? (
              <p className="quiet-note" role="status">
                Loading…
              </p>
            ) : items.length === 0 ? (
              <Blank title="No V2 incidents yet">
                An incident opens automatically when a connected source reports a
                rejected, timed out, or conflicting workflow step.
              </Blank>
            ) : (
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Incident</th>
                      <th>Env</th>
                      <th>Investigation</th>
                      <th>Service</th>
                      <th>Customers</th>
                      <th>Opened (UTC)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((item) => {
                      const [invTone, invLabel] =
                        INVESTIGATION_LABEL[item.investigation.status];
                      const [svcTone, svcLabel] =
                        SERVICE_STATE_LABEL[item.service_state];
                      return (
                        <tr key={item.incident_id}>
                          <td>
                            <button
                              className="case-link text-link"
                              style={{ textAlign: "left" }}
                              onClick={() => selectIncident(item.incident_id)}
                            >
                              <strong>{item.title}</strong>
                              <small>
                                {item.status === "closed" ? "Closed" : "Open"} ·{" "}
                                <code>{item.incident_id.slice(0, 8)}</code>
                              </small>
                            </button>
                          </td>
                          <td>{item.environment}</td>
                          <td>
                            <Tag tone={invTone}>{invLabel}</Tag>
                          </td>
                          <td>
                            <Tag tone={svcTone}>{svcLabel}</Tag>
                          </td>
                          <td>
                            {item.unresolved} / {item.affected} open
                          </td>
                          <td>
                            <time dateTime={item.opened_at}>
                              {formatUtcTimestamp(item.opened_at)}
                            </time>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>
        </>
      )}
    </>
  );
}
