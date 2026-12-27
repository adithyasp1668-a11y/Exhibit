"use client";
import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { alertTitle, needsPerson } from "@/lib/live/cases";
import { api, ApiError } from "@/lib/live/client";
import { setReviewer, useReviewer } from "@/lib/live/reviewer";
import { AskBox } from "./ask-box";
import { Problem, StateTag } from "./bits";
import { useAction, useLive } from "./provider";

/** Sign in as a reviewer with the token from the backend's settings. */
export function Account({ onDone }: { onDone: () => void }) {
  const { config } = useLive();
  const reviewer = useReviewer();
  const { busy, error, run, setError } = useAction();
  const [token, setToken] = useState("");
  if (reviewer)
    return (
      <div className="stack">
        <p>
          Signed in as <strong>{reviewer.name}</strong>. Your decisions are saved
          under this name.
        </p>
        <button className="control" onClick={() => setReviewer(null)}>
          Sign out
        </button>
      </div>
    );
  if (config && !config.reviewers_configured)
    return (
      <p>
        Ask your administrator to add reviewers to <code>EXHIBIT_REVIEWERS</code> on the server, then try again.
      </p>
    );
  return (
    <form
      className="stack"
      onSubmit={(event) => {
        event.preventDefault();
        const entered = token.trim();
        if (!entered) return setError("Enter your reviewer token.");
        void run("sign-in", async () => {
          try {
            const { reviewer: name } = await api.whoAmI(entered);
            setReviewer({ name, token: entered });
            onDone();
          } catch (reason) {
            throw reason instanceof ApiError && reason.status === 401
              ? new Error("That token isn’t right. Check it and try again.")
              : reason;
          }
        });
      }}
    >
      <p>
        Anyone can look around. Accepting a cause or running a fix needs a
        reviewer.
      </p>
      <label className="field">
        Reviewer token (ask your team for your sign-in code)
        <input
          type="password"
          autoComplete="off"
          value={token}
          onChange={(event) => setToken(event.target.value)}
        />
      </label>
      <p className="quiet-note">
        It stays in this tab and is forgotten when you close it.
      </p>
      <Problem>{error}</Problem>
      <button className="solid-link" disabled={Boolean(busy)}>
        {busy ? "Checking…" : "Sign in"}
      </button>
    </form>
  );
}

/** Everything that waits for a person: causes, fixes and unanswered checks. */
export function Inbox({ onDone }: { onDone: () => void }) {
  const { cases, openSteps } = useLive();
  const waiting = (cases ?? []).filter((item) => needsPerson(item));
  const listed = new Set(waiting.map((item) => item.id));
  const checks = openSteps.filter(
    (open) => !listed.has(open.transaction.incident_id),
  );
  if (!waiting.length && !checks.length)
    return <p>{cases ? "Nothing is waiting for you." : "Not connected yet."}</p>;
  return (
    <div className="command-list">
      {waiting.map((item) => (
        <Link key={item.id} href={`/incidents/${item.id}`} onClick={onDone}>
          {alertTitle(item.alert_name)}
          <StateTag item={item} />
        </Link>
      ))}
      {checks.map((open) => (
        <Link
          key={open.transaction.id}
          href={`/incidents/${open.transaction.incident_id}`}
          onClick={onDone}
        >
          Check the result on {open.transaction.incident_id}
        </Link>
      ))}
    </div>
  );
}

/** Asks about the case on screen, or lets you pick one first. */
export function Assistant({
  path,
  onDone,
}: {
  path: string;
  onDone: () => void;
}) {
  const { cases } = useLive();
  const router = useRouter();
  const known = cases?.filter((item) => item.causes.length) ?? [];
  const here = cases?.find((item) => path === `/incidents/${item.id}`);
  const [chosen, setChosen] = useState("");
  const item =
    known.find((other) => other.id === chosen) ??
    (here?.causes.length ? here : known[0]);
  if (!item)
    return <p>Finish an investigation first. Then you can ask about it.</p>;
  return (
    <div className="stack">
      <label className="field">
        About
        <select
          value={item.id}
          onChange={(event) => setChosen(event.target.value)}
        >
          {known.map((other) => (
            <option key={other.id} value={other.id}>
              {alertTitle(other.alert_name)} ({other.id.slice(-6)})
            </option>
          ))}
        </select>
      </label>
      <AskBox
        key={item.id}
        item={item}
        onOpen={() => {
          onDone();
          router.push(`/incidents/${item.id}`);
        }}
      />
    </div>
  );
}
