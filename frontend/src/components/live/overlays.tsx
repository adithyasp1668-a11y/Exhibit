"use client";
import { useSample } from "@/lib/live/sample";
import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { alertTitle, needsPerson } from "@/lib/live/cases";
import { signIn, signOut } from "@/lib/live/client";
import { useReviewer } from "@/lib/live/reviewer";
import { AskBox } from "./ask-box";
import { Problem, StateTag } from "./bits";
import { useAction, useLive } from "./provider";

/** Sign in with the name and code set up on the backend, or sign out. */
export function Account({ onDone }: { onDone?: () => void }) {
  const sample = useSample();
  const { config, canSignIn } = useLive();
  const reviewer = useReviewer();
  const { busy, error, run, setError } = useAction();
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  if (reviewer && !sample)
    return (
      <div className="stack">
        <p>
          Signed in as <strong>{reviewer.name}</strong>. Your decisions are saved
          under this name.
        </p>
        <Problem>{error}</Problem>
        <button
          className="control"
          disabled={Boolean(busy)}
          onClick={() => void run("sign-out", signOut)}
        >
          {busy ? "Signing out…" : "Sign out"}
        </button>
      </div>
    );
  if (!canSignIn || config?.reviewers_configured === false)
    return (
      <p>
        Nobody can sign in yet. Ask your administrator to add people to{" "}
        <code>EXHIBIT_REVIEWERS</code> on the server, then try again.
      </p>
    );
  return (
    <form
      className="stack"
      onSubmit={(event) => {
        event.preventDefault();
        const who = name.trim();
        const entered = code.trim();
        if (!who || !entered) return setError("Enter your name and your code.");
        void run("sign-in", () => signIn(who, entered)).then(
          (done) => done && onDone?.(),
        );
      }}
    >
      <label className="field">
        Name
        <input
          autoComplete="username"
          autoCapitalize="none"
          spellCheck={false}
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
      </label>
      <label className="field">
        Sign-in code (ask your team for yours)
        <input
          type="password"
          autoComplete="current-password"
          value={code}
          onChange={(event) => setCode(event.target.value)}
        />
      </label>
      <p className="quiet-note">You stay signed in for up to 8 hours.</p>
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
