"use client";

import { useRef, useState } from "react";
import { IS_MOCK_MODE, whoAmI } from "@/api";
import { getReviewerToken, setReviewer } from "@/lib/reviewer";
import { Overlay } from "./Controls";

export default function ReviewerSignIn({ backend, connection, onDismiss }) {
  const { status, config, reviewer, unverified } = backend;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const form = useRef(null);
  const available = status === "online" && config?.reviewers_configured;
  const signedIn = !IS_MOCK_MODE && !!getReviewerToken();

  async function signIn(event) {
    event.preventDefault();
    const current = event.currentTarget;
    const token = current.elements.token.value.trim();
    if (!token) return setError("Enter your reviewer token.");
    setBusy(true);
    setError("");
    try {
      const result = await whoAmI(token);
      if (form.current === current) setReviewer({ name: result.reviewer, token });
    } catch (err) {
      setError(err.status === 401 ? "Token not recognised. Check your reviewer token." : "Could not verify this session. Check the backend and browser storage.");
    } finally {
      setBusy(false);
    }
  }

  const access = IS_MOCK_MODE ? "Demo reviewer" :
    status !== "online" ? "Access unconfirmed" :
    !available ? "Reviewer access disabled" :
    unverified ? "Session unverified" :
    reviewer || "Signed out";

  return (
    <Overlay label="Environment and access" onDismiss={onDismiss}>
      <div className="ex-panel space-y-5 rounded-2xl p-5 sm:p-7 text-sm text-copy [overflow-wrap:anywhere]">
        <header className="flex items-center justify-between gap-3">
          <h2 className="text-xl font-semibold text-foreground">Environment and access</h2>
          <button className="ex-btn size-11 shrink-0 rounded-lg" onClick={onDismiss} aria-label="Close access panel">✕</button>
        </header>
        <section className="ex-well rounded-xl p-4 space-y-2">
          <h3 className="flex items-center gap-2 font-medium text-foreground">
            <span className={`ex-led ${connection.led}`} />{connection.label}
          </h3>
          <p>{IS_MOCK_MODE ? "This workspace uses built-in incidents. Reviews and actions are simulated in this browser." :
            status === "online" ? connection.title + ". This checks the configuration endpoint only. Telemetry and model availability are separate." :
            "Waiting for the configuration endpoint. Exhibit checks again every 10 seconds."}</p>
        </section>
        <section className="space-y-2" role="status">
          <p className="font-mono text-xs uppercase tracking-wider text-ice">Reviewer</p>
          <h3 className="text-lg font-semibold text-foreground">{access}</h3>
          <p>{IS_MOCK_MODE ? "Try reviewing a diagnosis, previewing a dry run or approving and blocking a sample action. No token is needed." :
            reviewer ? "You can review diagnoses and request dry runs, approvals or blocks when the case allows. Decisions are recorded under your name." :
            "Diagnosis reviews, dry runs, approvals and blocks require a verified reviewer."}</p>
          {!IS_MOCK_MODE && status === "online" && !available && <p>The backend has no reviewers configured.</p>}
        </section>
        {signedIn ? (
          <button className="ex-btn min-h-11 px-4 rounded-lg" onClick={() => setReviewer(null)}>Sign out</button>
        ) : !IS_MOCK_MODE && available && (
          <form ref={form} onSubmit={signIn} className="space-y-3 border-t border-line pt-4">
            <label className="block">Reviewer token
              <input name="token" type="password" autoComplete="off" className="ex-well mt-2 w-full rounded-lg p-3 text-base" />
            </label>
            <p className="text-xs text-muted">The token stays in this tab’s session storage until you sign out or close the tab.</p>
            {error && <p role="alert" className="text-critical">{error}</p>}
            <button disabled={busy} className="ex-btn ex-btn-primary min-h-11 px-4 rounded-lg">{busy ? "Checking…" : "Sign in"}</button>
          </form>
        )}
      </div>
    </Overlay>
  );
}
