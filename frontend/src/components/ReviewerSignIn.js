"use client";

import { useEffect, useRef, useState } from "react";
import { IS_MOCK_MODE, whoAmI } from "@/api";
import { getReviewer, onReviewerChange, setReviewer } from "@/lib/reviewer";

/** Lets a reviewer enter their token. Needed to review diagnoses and run or block actions. */
export default function ReviewerSignIn({ up = false, fullWidth = false }) {
  const [reviewer, setState] = useState(null);
  const [open, setOpen] = useState(false);
  const [token, setToken] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const panelRef = useRef(null);

  useEffect(() => {
    // Read the session's reviewer after mount (sessionStorage is browser-only).
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setState(getReviewer());
    return onReviewerChange(setState);
  }, []);

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => e.key === "Escape" && setOpen(false);
    const onClick = (e) => panelRef.current && !panelRef.current.contains(e.target) && setOpen(false);
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onClick);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", onClick);
    };
  }, [open]);

  if (IS_MOCK_MODE) return null;

  const signIn = async (e) => {
    e.preventDefault();
    const value = token.trim();
    if (!value) {
      setError("Enter your reviewer token.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const { reviewer: name } = await whoAmI(value);
      setReviewer({ name, token: value });
      setToken("");
      setOpen(false);
    } catch (err) {
      setError(err.status === 401 ? "That token isn't recognised." : err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="relative" ref={panelRef}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-haspopup="dialog"
        className={`ex-btn px-3 py-1.5 rounded-lg text-xs ${fullWidth ? "w-full justify-start" : ""}`}
      >
        <span className={`ex-led shrink-0 ${reviewer ? "bg-positive" : "bg-subtle"}`} aria-hidden="true" />
        <span>{reviewer ? `Reviewer: ${reviewer.name}` : "Sign in"}</span>
      </button>

      {open && (
        <div
          role="dialog"
          aria-label="Reviewer sign-in"
          className={`ex-panel absolute z-40 w-64 max-w-full rounded-xl p-4 space-y-3 ${
            up ? "left-0 bottom-full mb-2" : "right-0 mt-2"
          }`}
        >
          {reviewer ? (
            <>
              <p className="text-xs text-foreground">
                Signed in as <strong className="font-mono">{reviewer.name}</strong>. Your decisions and approvals are recorded
                under this name.
              </p>
              <button
                type="button"
                onClick={() => {
                  setReviewer(null);
                  setOpen(false);
                }}
                className="ex-btn px-3 py-1.5 rounded-md text-xs w-full"
              >
                Sign out
              </button>
            </>
          ) : (
            <form onSubmit={signIn} className="space-y-2.5" noValidate>
              <label htmlFor="reviewer-token" className="block text-xs text-foreground">
                Reviewer token
              </label>
              <input
                id="reviewer-token"
                type="password"
                autoComplete="off"
                autoFocus
                value={token}
                onChange={(e) => setToken(e.target.value)}
                className="ex-well w-full px-3 py-2 rounded-md text-xs text-foreground font-mono"
              />
              <p className="text-caption text-muted">
                Needed to review diagnoses and to dry run, approve or block actions. Tokens are set in EXHIBIT_REVIEWERS on the
                backend and kept only for this tab.
              </p>
              {error && (
                <p role="alert" className="text-caption font-mono text-critical">
                  {error}
                </p>
              )}
              <button type="submit" disabled={busy} className="ex-btn ex-btn-primary px-3 py-1.5 rounded-md text-xs w-full font-semibold">
                {busy ? "Checking…" : "Sign in"}
              </button>
            </form>
          )}
        </div>
      )}
    </div>
  );
}
