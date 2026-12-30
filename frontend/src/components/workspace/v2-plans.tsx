"use client";
import { type FormEvent, useState } from "react";
import { Problem, SignInFirst, Tag } from "@/components/live/bits";
import { useAction, useSignIn } from "@/components/live/provider";
import { formatUtcTimestamp } from "@/lib/format";
import { v2Api } from "@/lib/v2/client";
import {
  canProposePlan,
  describeChange,
  PLAN_STATE_LABEL,
  planActions,
  POLICY_MODE_LABEL,
  postDispatchEvidence,
  shortRev,
} from "@/lib/v2/helpers";
import type {
  V2Change,
  V2IncidentDetail,
  V2Plan,
  V2Policy,
  V2SettlementOutcome,
} from "@/lib/v2/types";
import { Panel } from "./common";

function ChangeDiff({
  change,
  baseRevision,
}: {
  change: V2Change;
  baseRevision?: string;
}) {
  const diff = describeChange(change, baseRevision);
  return (
    <div className="trial">
      <strong>
        {diff.kindLabel}: <code>{diff.target}</code>
      </strong>
      <div className="record-lines">
        <div>
          <small>Before</small>
          <code className="was">{diff.before}</code>
        </div>
        <div>
          <small>After</small>
          <code className="now">{diff.after}</code>
        </div>
      </div>
    </div>
  );
}

function PlanCard({
  plan,
  incident,
  policy,
  onUpdated,
  onSelectEvidence,
}: {
  plan: V2Plan;
  incident: V2IncidentDetail;
  policy: V2Policy | null;
  onUpdated: () => void;
  onSelectEvidence: (evidenceId: string) => void;
}) {
  const { reviewer } = useSignIn();
  const { busy, error, run } = useAction();
  const [decisionReason, setDecisionReason] = useState("");
  const [confirmExecute, setConfirmExecute] = useState(false);
  // Once sent from here, the button stays away until the server says that nothing was sent.
  const [sent, setSent] = useState(false);
  const [reconcileOutcome, setReconcileOutcome] =
    useState<V2SettlementOutcome>(plan.state === "applied" ? "not_recovered" : "applied");
  const [reconcileEvidence, setReconcileEvidence] = useState("");
  const [reconcileReason, setReconcileReason] = useState("");

  const [tone, label, meaning] = PLAN_STATE_LABEL[plan.state];
  const actions = planActions(plan, policy, reviewer);
  const postEvidence = postDispatchEvidence(incident.evidence, plan);

  const submitDecision = (decision: "approve" | "reject") => {
    void run(decision, async () => {
      await v2Api.reviewPlan(plan.plan_id, {
        decision,
        reason: decisionReason.trim(),
        plan_digest: plan.plan_digest,
      });
      setDecisionReason("");
      onUpdated();
    });
  };

  const readSent = async () => {
    const now = await v2Api.plan(plan.plan_id);
    if (now.state === "approved" && !now.dispatched_at) setSent(false);
    onUpdated();
  };
  const executeOnce = () => {
    setSent(true);
    setConfirmExecute(false);
    void run("execute", async () => {
      try {
        await v2Api.executePlan(plan.plan_id, { plan_digest: plan.plan_digest });
        onUpdated();
      } catch (reason) {
        // The answer may be lost although the change was sent, so ask instead of offering it again.
        await readSent().catch(() => undefined);
        throw reason;
      }
    });
  };

  const checkVerification = () => {
    void run("verify", async () => {
      await v2Api.verifyPlan(plan.plan_id);
      onUpdated();
    });
  };

  const submitReconcile = (event: FormEvent) => {
    event.preventDefault();
    void run("reconcile", async () => {
      await v2Api.reconcilePlan(plan.plan_id, {
        outcome: reconcileOutcome,
        evidence_id: reconcileEvidence,
        reason: reconcileReason.trim(),
      });
      setReconcileReason("");
      setReconcileEvidence("");
      onUpdated();
    });
  };

  return (
    <article className="cause" data-lead={plan.state === "proposed" || plan.state === "unknown" || undefined}>
      <header>
        <div>
          <h3>
            {plan.service} · {plan.change.type === "set_config" ? plan.change.key : shortRev(plan.change.revision)}
          </h3>
          <span>
            Plan <code>{plan.plan_id.slice(0, 8)}</code> · check service{" "}
            <code>{plan.check_service}</code>
          </span>
        </div>
        <Tag tone={tone}>{label}</Tag>
      </header>

      <p>{plan.detail || meaning}</p>

      <dl className="facts" style={{ marginTop: 12, marginBottom: 12 }}>
        <div>
          <dt>Base revision</dt>
          <dd><code>{shortRev(plan.base_revision)}</code></dd>
        </div>
        <div>
          <dt>Policy revision</dt>
          <dd><code>{plan.policy_revision}</code></dd>
        </div>
        <div>
          <dt>Plan digest</dt>
          <dd><code>{plan.plan_digest.slice(0, 12)}…</code></dd>
        </div>
        <div>
          <dt>Expires (UTC)</dt>
          <dd><time dateTime={plan.expires_at}>{formatUtcTimestamp(plan.expires_at)}</time></dd>
        </div>
        <div>
          <dt>Proposed by</dt>
          <dd>{plan.proposed_by}</dd>
        </div>
        {plan.approved_by && (
          <div>
            <dt>Approved by</dt>
            <dd>{plan.approved_by}</dd>
          </div>
        )}
        {plan.applied_at && (
          <div>
            <dt>Applied (UTC)</dt>
            <dd><time dateTime={plan.applied_at}>{formatUtcTimestamp(plan.applied_at)}</time></dd>
          </div>
        )}
        {plan.dispatched_by && (
          <div>
            <dt>Dispatched by</dt>
            <dd>{plan.dispatched_by}</dd>
          </div>
        )}
      </dl>

      <ChangeDiff change={plan.change} baseRevision={plan.base_revision} />

      <div className="stack" style={{ marginTop: 12 }}>
        <div>
          <strong>Reason:</strong> {plan.reason}
        </div>
        <div>
          <strong>Rollback:</strong> {plan.rollback}
        </div>
        <div className="chips">
          {plan.evidence_ids.map((id) => (
            <button key={id} type="button" onClick={() => onSelectEvidence(id)}>
              {id}
            </button>
          ))}
        </div>

        {plan.tests.length > 0 && (
          <div className="trial">
            <strong>Test results in an isolated copy</strong>
            <table>
              <thead>
                <tr>
                  <th>Test</th>
                  <th>Result</th>
                  <th>Detail</th>
                </tr>
              </thead>
              <tbody>
                {plan.tests.map((test) => (
                  <tr key={test.name}>
                    <td><code>{test.name}</code></td>
                    <td>
                      <Tag tone={test.ok ? "good" : "bad"}>
                        {test.ok ? "Passed" : "Failed"}
                      </Tag>
                    </td>
                    <td>{test.detail}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {plan.checks.length > 0 && (
          <div className="trial">
            <strong>Live readiness checks</strong>
            <ul className="plain-list" style={{ marginTop: 6 }}>
              {plan.checks.map((item) => (
                <li key={item.check}>
                  <Tag tone={item.ok ? "good" : "bad"}>
                    {item.ok ? "Pass" : "Fail"}
                  </Tag>
                  <span>
                    <strong>{item.check}</strong>: {item.detail}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {plan.verification && (
          <div className="trial">
            <strong>
              Independent verification ·{" "}
              {plan.verification.result === "verified"
                ? "Verified"
                : plan.verification.result === "not_recovered"
                  ? "Not recovered"
                  : "Waiting for fresh readings"}
            </strong>
            <small>
              Checked {formatUtcTimestamp(plan.verification.checked_at)}
            </small>
            <ul className="plain-list" style={{ marginTop: 6 }}>
              {plan.verification.checks.map((item) => (
                <li key={item.check}>
                  <Tag tone={item.ok ? "good" : "bad"}>
                    {item.ok ? "Pass" : "Waiting / fail"}
                  </Tag>
                  <span>{item.detail}</span>
                </li>
              ))}
            </ul>
            {plan.verification.evidence_ids.length > 0 && (
              <div className="chips">
                {plan.verification.evidence_ids.map((id) => (
                  <button key={id} type="button" onClick={() => onSelectEvidence(id)}>
                    {id}
                  </button>
                ))}
              </div>
            )}
          </div>
        )}

        <Problem>{error}</Problem>

        {/* Review (approve / reject) */}
        {(plan.state === "proposed" || plan.state === "approved") && (
          <div className="confirm">
            <strong>Reviewer decision</strong>
            {!reviewer ? (
              <SignInFirst>Sign in as a reviewer to approve or reject this plan.</SignInFirst>
            ) : !actions.canApprove && !actions.canReject ? (
              <p className="quiet-note">
                {actions.approveReason || actions.rejectReason}
              </p>
            ) : (
              <>
                <label className="field">
                  Decision reason (5–400 characters)
                  <input
                    type="text"
                    minLength={5}
                    maxLength={400}
                    placeholder="Checked diff, tests, and evidence"
                    value={decisionReason}
                    onChange={(event) => setDecisionReason(event.target.value)}
                  />
                </label>
                <div className="start">
                  {actions.canApprove && (
                    <button
                      type="button"
                      className="control strong"
                      disabled={Boolean(busy) || decisionReason.trim().length < 5}
                      onClick={() => submitDecision("approve")}
                    >
                      {busy === "approve" ? "Approving…" : "Approve plan"}
                    </button>
                  )}
                  {actions.canReject && (
                    <button
                      type="button"
                      className="control"
                      disabled={Boolean(busy) || decisionReason.trim().length < 5}
                      onClick={() => submitDecision("reject")}
                    >
                      {busy === "reject" ? "Rejecting…" : "Reject plan"}
                    </button>
                  )}
                </div>
                {!actions.canApprove && actions.approveReason && (
                  <p className="quiet-note">Approve unavailable: {actions.approveReason}</p>
                )}
              </>
            )}
          </div>
        )}

        {/* Execute approved plan once */}
        {plan.state === "approved" && (
          <div className="confirm">
            <strong>Execution (sends once to executor)</strong>
            {sent ? (
              <div className="start">
                <p className="quiet-note" role="status">
                  {busy === "execute"
                    ? "Sending this change once…"
                    : "You already asked to send this change, and its result is not known here yet. Check it first, so it is never sent twice."}
                </p>
                <button
                  type="button"
                  className="control"
                  disabled={Boolean(busy)}
                  onClick={() => void run("check", readSent)}
                >
                  {busy === "check" ? "Checking…" : "Check what happened"}
                </button>
              </div>
            ) : !actions.canExecute ? (
              <p className="quiet-note">{actions.executeReason}</p>
            ) : confirmExecute ? (
              <div className="stack">
                <p>
                  This sends plan digest <code>{plan.plan_digest.slice(0, 16)}…</code>{" "}
                  to the executor once for <strong>{plan.service}</strong>. It will not
                  be retried automatically if the response is lost.
                </p>
                <div className="start">
                  <button
                    type="button"
                    className="control strong"
                    disabled={Boolean(busy)}
                    onClick={executeOnce}
                  >
                    Confirm &amp; execute once
                  </button>
                  <button
                    type="button"
                    className="control"
                    disabled={Boolean(busy)}
                    onClick={() => setConfirmExecute(false)}
                  >
                    Cancel
                  </button>
                </div>
              </div>
            ) : (
              <button
                type="button"
                className="control strong"
                onClick={() => setConfirmExecute(true)}
              >
                Execute approved plan
              </button>
            )}
          </div>
        )}

        {/* Verify applied plan */}
        {plan.state === "applied" && (
          <div className="start">
            {actions.canVerify ? (
              <button
                type="button"
                className="control strong"
                disabled={Boolean(busy)}
                onClick={checkVerification}
              >
                {busy === "verify" ? "Checking…" : "Check independent verification"}
              </button>
            ) : (
              <p className="quiet-note">{actions.verifyReason}</p>
            )}
          </div>
        )}

        {/* Reconcile unknown or applied outcomes */}
        {(plan.state === "unknown" || plan.state === "applied") && (
          <details className="more">
            <summary>Reconcile outcome manually</summary>
            {actions.reconcileOutcomes.length === 0 ? (
              <p className="quiet-note">{actions.reconcileReason}</p>
            ) : (
              <form className="stack" onSubmit={submitReconcile}>
                <p className="quiet-note">
                  Use only an observation of <code>{plan.service}</code> or{" "}
                  <code>{plan.check_service}</code> that was made and
                  received after the change was sent.
                </p>
                <div className="field-pair">
                  <label className="field">
                    Verified outcome
                    <select
                      value={reconcileOutcome}
                      onChange={(event) =>
                        setReconcileOutcome(event.target.value as V2SettlementOutcome)
                      }
                    >
                      {actions.reconcileOutcomes.map((option) => (
                        <option key={option} value={option}>
                          {option === "applied"
                            ? "Applied (still verify recovery)"
                            : option === "not_applied"
                              ? "Not applied"
                              : "Not recovered"}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="field">
                    Post-dispatch observation
                    <select
                      required
                      value={reconcileEvidence}
                      onChange={(event) => setReconcileEvidence(event.target.value)}
                    >
                      <option value="">Select observation…</option>
                      {postEvidence.map((item) => (
                        <option key={item.evidence_id} value={item.evidence_id}>
                          {item.evidence_id} ({item.service} · {item.kind})
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
                {postEvidence.length === 0 && (
                  <p className="quiet-note">
                    No observations for {plan.service} or {plan.check_service} have been
                    seen after dispatch yet.
                  </p>
                )}
                <label className="field">
                  Reason (5–400 characters)
                  <input
                    type="text"
                    required
                    minLength={5}
                    maxLength={400}
                    placeholder="What the post-dispatch reading established"
                    value={reconcileReason}
                    onChange={(event) => setReconcileReason(event.target.value)}
                  />
                </label>
                <button
                  type="submit"
                  className="control strong"
                  disabled={Boolean(busy) || !reconcileEvidence || reconcileReason.trim().length < 5}
                >
                  {busy === "reconcile" ? "Saving…" : "Record reconciliation"}
                </button>
              </form>
            )}
          </details>
        )}
      </div>
    </article>
  );
}

function ProposePlanForm({
  incident,
  policy,
  onCreated,
}: {
  incident: V2IncidentDetail;
  policy: V2Policy;
  onCreated: () => void;
}) {
  const { busy, error, run } = useAction();
  const suggested = incident.report?.proposed_change;
  const firstFinding = incident.report?.findings[0];
  const initialDeployed =
    incident.evidence.find(
      (item) => item.service === (firstFinding?.service ?? policy.services[0]) && item.deployed_sha,
    )?.deployed_sha ?? "";

  const [service, setService] = useState(
    firstFinding?.service && policy.services.includes(firstFinding.service)
      ? firstFinding.service
      : policy.services[0] ?? "",
  );
  const [checkService, setCheckService] = useState("");
  const [baseRevision, setBaseRevision] = useState(initialDeployed);
  const [changeType, setChangeType] = useState<"set_config" | "deploy_revision">(
    suggested?.type === "deploy_revision" && policy.changes.includes("deploy_revision")
      ? "deploy_revision"
      : policy.changes.includes("set_config")
        ? "set_config"
        : "deploy_revision",
  );
  const [configKey, setConfigKey] = useState(
    suggested?.type === "set_config"
      ? suggested.key
      : policy.config_keys[0] ?? "",
  );
  const [fromValue, setFromValue] = useState(
    suggested?.type === "set_config" ? suggested.from_value : "",
  );
  const [toValue, setToValue] = useState(
    suggested?.type === "set_config" ? suggested.to_value : "",
  );
  const [revision, setRevision] = useState(
    suggested?.type === "deploy_revision" ? suggested.revision : "",
  );
  const [reason, setReason] = useState("");
  const [pickedEvidence, setPickedEvidence] = useState<string[]>(
    firstFinding?.supporting_ids ?? [],
  );

  const toggleEvidence = (evidenceId: string) => {
    setPickedEvidence((curr) =>
      curr.includes(evidenceId)
        ? curr.filter((item) => item !== evidenceId)
        : [...curr, evidenceId],
    );
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const change: V2Change =
      changeType === "set_config"
        ? {
            type: "set_config",
            key: configKey.trim(),
            from_value: fromValue.trim(),
            to_value: toValue.trim(),
          }
        : { type: "deploy_revision", revision: revision.trim() };

    void run("propose", async () => {
      await v2Api.proposePlan(incident.incident_id, {
        service,
        check_service: checkService.trim() || undefined,
        base_revision: baseRevision.trim(),
        change,
        evidence_ids: pickedEvidence,
        reason: reason.trim(),
      });
      setReason("");
      onCreated();
    });
  };

  return (
    <details className="more">
      <summary>Propose a recovery plan (tests in isolation, changes nothing)</summary>
      <form className="stack" onSubmit={submit}>
        <div className="field-pair">
          <label className="field">
            Target service
            <select value={service} onChange={(event) => setService(event.target.value)}>
              {policy.services.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            Check service (optional)
            <input
              type="text"
              placeholder={service}
              value={checkService}
              onChange={(event) => setCheckService(event.target.value)}
            />
          </label>
        </div>

        <div className="field-pair">
          <label className="field">
            Base revision (40-hex SHA or sha256:…)
            <input
              type="text"
              required
              placeholder="0000… or sha256:…"
              value={baseRevision}
              onChange={(event) => setBaseRevision(event.target.value)}
            />
          </label>
          <label className="field">
            Change type
            <select
              value={changeType}
              onChange={(event) =>
                setChangeType(event.target.value as "set_config" | "deploy_revision")
              }
            >
              {policy.changes.map((type) => (
                <option key={type} value={type}>
                  {type === "set_config" ? "Configuration change (set_config)" : "Deploy revision"}
                </option>
              ))}
            </select>
          </label>
        </div>

        {changeType === "set_config" ? (
          <div className="field-pair">
            <label className="field">
              Config key
              <select value={configKey} onChange={(event) => setConfigKey(event.target.value)}>
                {policy.config_keys.map((key) => (
                  <option key={key} value={key}>
                    {key}
                  </option>
                ))}
              </select>
            </label>
            <div className="field-pair">
              <label className="field">
                Before value
                <input
                  type="text"
                  required
                  value={fromValue}
                  onChange={(event) => setFromValue(event.target.value)}
                />
              </label>
              <label className="field">
                After value
                <input
                  type="text"
                  required
                  value={toValue}
                  onChange={(event) => setToValue(event.target.value)}
                />
              </label>
            </div>
          </div>
        ) : (
          <label className="field">
            Target revision (40-hex SHA or sha256:…)
            <input
              type="text"
              required
              value={revision}
              onChange={(event) => setRevision(event.target.value)}
            />
          </label>
        )}

        <fieldset className="evidence-picks">
          <legend>Supporting evidence ({pickedEvidence.length} selected)</legend>
          {incident.evidence.map((item) => (
            <label key={item.evidence_id}>
              <input
                type="checkbox"
                checked={pickedEvidence.includes(item.evidence_id)}
                onChange={() => toggleEvidence(item.evidence_id)}
              />
              <span>
                <code>{item.evidence_id}</code> — {item.summary}
                {item.stale ? " (stale)" : ""}
              </span>
            </label>
          ))}
        </fieldset>

        <label className="field">
          Proposal reason (5–400 characters)
          <input
            type="text"
            required
            minLength={5}
            maxLength={400}
            placeholder="Why this exact change addresses the confirmed cause"
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
        </label>

        <Problem>{error}</Problem>
        <button
          type="submit"
          className="control strong"
          disabled={Boolean(busy) || pickedEvidence.length === 0 || reason.trim().length < 5}
        >
          {busy === "propose" ? "Testing in isolation…" : "Propose & run isolated tests"}
        </button>
      </form>
    </details>
  );
}

export function V2PlansPanel({
  incident,
  policy,
  policyError,
  onUpdated,
  onSelectEvidence,
}: {
  incident: V2IncidentDetail;
  policy: V2Policy | null;
  policyError?: string;
  onUpdated: () => void;
  onSelectEvidence: (evidenceId: string) => void;
}) {
  const { reviewer } = useSignIn();
  const proposeGate = canProposePlan(incident, policy, reviewer);
  const policyTag = policy ? POLICY_MODE_LABEL[policy.mode] : null;

  return (
    <Panel
      title="Recovery plans & approvals"
      action={
        policyTag && <Tag tone={policyTag[0]}>{policyTag[1]}</Tag>
      }
    >
      <div className="case-body">
        {policyError && <Problem>{policyError}</Problem>}
        {policy && (
          <div className="decision">
            <strong>
              Environment policy: <code>{policy.environment}</code> (rev{" "}
              <code>{policy.policy_revision}</code>)
            </strong>
            <small>
              Executor: {policy.executor_connected ? "configured" : "not configured"} ·
              Separate approver: {policy.separate_approver ? "required" : "not required"} ·
              Window: {Math.round(policy.plan_valid_s / 60)} min · Services:{" "}
              {policy.services.length ? policy.services.join(", ") : "none"} · Changes:{" "}
              {policy.changes.length ? policy.changes.join(", ") : "none"}
            </small>
          </div>
        )}

        {proposeGate.allowed && policy ? (
          <ProposePlanForm
            key={`${incident.incident_id}:${incident.report ? "reported" : "waiting"}`}
            incident={incident}
            policy={policy}
            onCreated={onUpdated}
          />
        ) : (
          <p className="quiet-note">
            Proposing a recovery plan is unavailable: {proposeGate.reason}
          </p>
        )}

        {incident.plans.length === 0 ? (
          <p className="quiet-note">
            No recovery plans have been proposed for this incident yet.
          </p>
        ) : (
          incident.plans.map((plan) => (
            <PlanCard
              key={plan.plan_id}
              plan={plan}
              incident={incident}
              policy={policy}
              onUpdated={onUpdated}
              onSelectEvidence={onSelectEvidence}
            />
          ))
        )}
      </div>
    </Panel>
  );
}
