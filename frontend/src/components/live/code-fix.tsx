"use client";

import { useState } from "react";
import { useSample } from "@/lib/live/sample";
import { deploymentBlock, diagnosisBlock } from "@/lib/live/incident-outcome";
import { api } from "@/lib/live/client";
import { evidenceIds, evidenceKind, when } from "@/lib/live/cases";
import type { Case, CodeFix } from "@/lib/live/types";
import { Problem, SignInFirst, Tag } from "./bits";
import { useAction, useLive, useLoad, useSignIn } from "./provider";

export const STATES: Record<CodeFix["status"], { tone: "good" | "bad" | "act" | "quiet"; label: string }> = {
  checked: { tone: "act", label: "Dry run passed. Waiting for approval" },
  blocked: { tone: "bad", label: "Blocked" },
  opening: { tone: "act", label: "Opening the pull request" },
  failed: { tone: "bad", label: "The pull request was not opened" },
  open: { tone: "act", label: "Pull request open" },
  closed: { tone: "bad", label: "Dropped" },
  merged: { tone: "act", label: "Merged. Check the running service" },
  working: { tone: "good", label: "Working again" },
  not_working: { tone: "bad", label: "Still failing" },
};
const TESTS = {
  none: "The repository ran no tests for it",
  running: "Its tests are still running",
  passed: "Its tests passed",
  failed: "Its tests failed. Do not merge it",
};
const DONE = ["blocked", "failed", "closed", "working", "not_working"];

export const hasCode = (item: Case) =>
  evidenceIds(item).some((id) => evidenceKind(id) === "code");

function Checks({ fix }: { fix: CodeFix }) {
  const { check } = fix;
  if (!check) return null;
  if (fix.status === "open")
    return <p>{TESTS[fix.tests ?? "none"]}. Checked {when(check.checked_at)} UTC.</p>;
  const rows: [string, boolean | null, string, string][] = [
    ["Fix on the main branch", check.code_changed, "Yes", "No"],
    ["Service answers", check.answers, "Yes", "No"],
    ["Fix is running", check.deployed, "Yes", "Not yet"],
  ];
  return (
    <table>
      <caption>Checked {when(check.checked_at)} UTC</caption>
      <tbody>
        {rows.map(([name, value, yes, no]) => (
          <tr key={name}>
            <th scope="row">{name}</th>
            <td>{value === null ? "Could not be told" : value ? yes : no}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function NewFix({ item }: { item: Case }) {
  const { reload } = useLive();
  const { busy, error, run, setError } = useAction();
  const id = evidenceIds(item).find((ref) => evidenceKind(ref) === "code") ?? "";
  const code = useLoad(id, () => api.evidence(id));
  const paths =
    code.data?.type === "code"
      ? [...new Set(code.data.snippets.map((part) => part.path))]
      : [];
  // The file that the cause names comes first.
  const claims = item.causes[0]?.claims.map((claim) => claim.text).join(" ") ?? "";
  const named = (name: string) => Number(claims.includes(name.split("/").pop()!));
  paths.sort((a, b) => named(b) - named(a));
  const [path, setPath] = useState("");
  const [before, setBefore] = useState("");
  const [after, setAfter] = useState("");
  const [reason, setReason] = useState("");
  return (
    <form
      className="stack"
      onSubmit={(event) => {
        event.preventDefault();
        if (before.trim().length < 10) return setError("Copy at least one full line of the old code.");
        if (reason.trim().length < 10) return setError("Say what the change does.");
        void run("dry", async () => {
          await api.codeDryRun(item.id, {
            path: path || paths[0],
            before,
            after,
            reason: reason.trim(),
          });
          await reload(item.id);
        });
      }}
    >
      <label className="field">
        File
        <select value={path || paths[0] || ""} onChange={(event) => setPath(event.target.value)}>
          {paths.map((name) => (
            <option key={name}>{name}</option>
          ))}
        </select>
      </label>
      <label className="field">
        Old code
        <textarea rows={4} maxLength={8000} spellCheck={false} value={before} onChange={(event) => setBefore(event.target.value)} />
      </label>
      <label className="field">
        New code
        <textarea rows={4} maxLength={8000} spellCheck={false} value={after} onChange={(event) => setAfter(event.target.value)} />
      </label>
      <label className="field">
        What does it change?
        <textarea rows={2} maxLength={1000} value={reason} onChange={(event) => setReason(event.target.value)} />
      </label>
      <Problem>{error || code.error}</Problem>
      <button className="control strong" disabled={Boolean(busy) || !paths.length}>
        {busy ? "Checking…" : "Dry run"}
      </button>
      <p className="quiet-note">
        A dry run tries the change on the newest version of the file and shows
        the difference. It changes nothing on GitHub and runs no tests.
      </p>
    </form>
  );
}

/** A fix in the source code, from the dry run to the check after the deployment. */
export function CodeFixPanel({ item, deploymentReview = false, onReviewEvidence }: {
  item: Case;
  deploymentReview?: boolean;
  onReviewEvidence?: () => void;
}) {
  const { reload, link } = useLive();
  const sample = useSample();
  const { reviewer } = useSignIn();
  const { busy, error, run, setError } = useAction();
  const [again, setAgain] = useState("");
  const [note, setNote] = useState("");
  const [showRequirements, setShowRequirements] = useState(false);
  const [reviewing, setReviewing] = useState("");
  const fix = item.code_fix;
  const operator = reviewer?.roles.includes("operator") ? reviewer.name : null;
  const connectionBlock = sample ? "Sign in to approve changes to a live incident." :
    link !== "online" ? "Reconnect before reviewing this change." : null;
  const diagnosis = diagnosisBlock(item);
  const blocked = diagnosis ?? connectionBlock ?? deploymentBlock(item, operator);
  const canDraft = Boolean(operator && !connectionBlock && !diagnosis && hasCode(item));
  const confirming = !deploymentReview || reviewing === fix?.id;
  const deploy = deploymentReview && (!fix || fix.status === "checked") && (
    <div className="stack">
      {blocked && <p id="deployment-block">Deployment on hold. {blocked}</p>}
      <button type="button" className="control" disabled={Boolean(busy)}
        aria-describedby={blocked ? "deployment-block" : undefined}
        aria-expanded={blocked ? showRequirements : undefined}
        onClick={() => {
          if (blocked) setShowRequirements((shown) => !shown);
          else if (fix) setReviewing(fix.id);
        }}>
        Deploy change
      </button>
      {blocked && showRequirements && (
        <div className="stack">
          <strong>Before a pull request can open</strong>
          <ol>
            <li>The investigation must cite evidence supporting its diagnosis.</li>
            <li>An engineer must confirm the cause.</li>
            <li>An operator must dry-run the proposed code change.</li>
            <li>A different operator from the author and incident reporter must approve the diff.</li>
          </ol>
          {diagnosis && onReviewEvidence && (
            <button type="button" className="control" onClick={onReviewEvidence}>Review incident evidence</button>
          )}
        </div>
      )}
    </div>
  );
  if (!hasCode(item) && !fix) return deploy || null;

  const act = (name: string, work: () => Promise<unknown>) =>
    void run(name, async () => {
      try {
        await work();
        setNote("");
      } finally {
        await reload(item.id).catch(() => undefined);
      }
    });
  const drafting = !fix || (DONE.includes(fix.status) && again === fix.id);

  if (item.service === "customworks-header-lab") {
    const unavailable = connectionBlock || diagnosis || (!operator && "An operator must review this change.");
    return <section className="stack" aria-label="Practice deployment">
      <h3>Practice client only</h3>
      <p>Keep checkout validation in place. Set one key per checkout and reuse it on retries. No GitHub writes or requests to the shop.</p>
      {unavailable && <p>{unavailable}</p>}
      {(!fix || fix.status === "closed") && <button type="button" className="control"
        disabled={!!unavailable || !!busy} onClick={() => act("preview", () => api.practicePreview(item.id))}>
        {busy ? "Checking…" : "Run dry run"}</button>}
      {fix && <>
        <pre className="command" aria-label="Sandbox diff">{fix.diff}</pre>
        <p>{fix.note}</p>
        {fix.status === "checked" && <>
          <p>{blocked || "Review the diff and approve only this isolated client configuration."}</p>
          <button type="button" className="control" disabled={!!blocked || !!busy}
            onClick={() => setReviewing(fix.id)}>Deploy change</button>
          {reviewing === fix.id && <button type="button" className="control strong" disabled={!!blocked || !!busy}
            onClick={() => act("deploy", () => api.practiceDeploy(item.id, fix.id))}>Approve sandbox deployment</button>}
          <button type="button" className="text-link" disabled={!!unavailable || !!busy}
            onClick={() => act("block", () => api.codeBlock(item.id, fix.id, "Practice change declined"))}>Block change</button>
        </>}
        {fix.status === "blocked" && <p>Practice change blocked.</p>}
        {fix.status === "working" && <>
          <p>Practice configuration active for this incident. Approved by {fix.decided_by}.</p>
          <button type="button" className="control" disabled={!!unavailable || !!busy}
            onClick={() => act("check", () => api.practiceCheck(item.id, fix.id))}>Check deployed headers</button>
        </>}
      </>}
      <Problem>{error}</Problem>
    </section>;
  }

  return (
    <section className="stack" aria-label="Fix in the code">
      <h3>Fix in the code</h3>
      {!deploymentReview && item.status !== "confirmed" && (!fix || fix.status === "checked") && (
        <p>Accept the cause first. Then you can change the code here.</p>
      )}
      {fix && !drafting && (
        <>
          <Tag tone={STATES[fix.status].tone}>{STATES[fix.status].label}</Tag>
          <p>
            {fix.reason} Written by {fix.author}
            {fix.decided_by && `, ${fix.status === "blocked" ? "blocked" : "approved"} by ${fix.decided_by}`}.
          </p>
          <pre className="command" tabIndex={0} aria-label="Code difference">{fix.diff}</pre>
          {fix.pull_url?.startsWith("https://github.com/") && (
            <a className="text-link" href={fix.pull_url} target="_blank" rel="noopener noreferrer">
              Open pull request {fix.pull_number}
            </a>
          )}
          <Checks fix={fix} />
          {fix.note && <p>{fix.settled_by ? `${fix.settled_by}: ` : ""}{fix.note}</p>}
        </>
      )}
      {!confirming && deploy}
      {!reviewer && <SignInFirst>Sign in as a reviewer to change the code.</SignInFirst>}
      {operator && fix?.status === "checked" && (
        <>
          <label className="field">
            Reason, if you block it
            <textarea rows={2} maxLength={2000} value={note} onChange={(event) => setNote(event.target.value)} />
          </label>
          <div className="button-row">
            {confirming && <button
              className="control strong"
              disabled={Boolean(busy) || Boolean(blocked)}
              onClick={() => act("approve", () => api.codeApprove(item.id, fix.id))}
            >
              {busy === "approve" ? "Opening…" : "Approve and open pull request"}
            </button>}
            <button
              className="control"
              disabled={Boolean(busy)}
              onClick={() =>
                note.trim()
                  ? act("block", () => api.codeBlock(item.id, fix.id, note.trim()))
                  : setError("Say why you are blocking it.")
              }
            >
              Block
            </button>
          </div>
          <p className="quiet-note">
            {confirming && blocked ? blocked : "Exhibit opens the pull request. A person merges it on GitHub."}
          </p>
        </>
      )}
      {operator && fix && (fix.status === "open" || fix.status === "merged") && (
        <button className="control" disabled={Boolean(busy)} onClick={() => act("check", () => api.codeCheck(item.id, fix.id))}>
          {busy === "check" ? "Checking…" : fix.status === "open" ? "Check pull request" : "Check the service again"}
        </button>
      )}
      {operator && fix?.status === "merged" && (
        <>
          <label className="field">
            Repeat what the customer did. What happened?
            <textarea rows={2} maxLength={1000} value={note} onChange={(event) => setNote(event.target.value)} />
          </label>
          <div className="button-row">
            {([true, false] as const).map((working) => (
              <button
                key={String(working)}
                className="control"
                disabled={Boolean(busy)}
                onClick={() =>
                  note.trim().length < 5
                    ? setError("Say what you saw.")
                    : act("settle", () => api.codeResult(item.id, fix.id, working, note.trim()))
                }
              >
                {working ? "It works again" : "Still failing"}
              </button>
            ))}
          </div>
        </>
      )}
      <Problem>{error}</Problem>
      {canDraft && fix && !drafting && DONE.includes(fix.status) && fix.status !== "working" && (
        <button className="control" onClick={() => setAgain(fix.id)}>Try another change</button>
      )}
      {canDraft && fix?.status === "checked" && again !== fix.id && (
        <button className="text-link" onClick={() => setAgain(fix.id)}>Edit the change</button>
      )}
      {canDraft && (drafting || (fix?.status === "checked" && again === fix.id)) && (
        <NewFix key={fix?.id ?? "first"} item={item} />
      )}
    </section>
  );
}
