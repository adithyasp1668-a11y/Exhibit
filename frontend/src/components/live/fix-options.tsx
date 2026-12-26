"use client";
import { api } from "@/lib/live/client";
import { canCompare, optionResult, when } from "@/lib/live/cases";
import type { Case } from "@/lib/live/types";
import { Problem, SignInFirst, Tag } from "./bits";
import { useAction, useLive, useSignIn } from "./provider";

/** Tries the usual fixes on copies of the practice cluster and lists them, best first. A person picks. */
export function FixOptions({ item }: { item: Case }) {
  const { reload, refresh } = useLive();
  const { reviewer } = useSignIn();
  const { busy, error, run } = useAction();
  const found = item.fix_comparison;
  const open = canCompare(item);
  const current = item.proposed_action?.command;
  if (!found && !open) return null;
  if (!found && !reviewer)
    // With a fix on the case, its own panel already asks to sign in.
    return current ? null : (
      <SignInFirst>Sign in as a reviewer to try the usual fixes.</SignInFirst>
    );

  const act = (name: string, work: () => Promise<unknown>) =>
    void run(name, async () => {
      try {
        await work();
      } finally {
        await reload(item.id).catch(() => undefined);
        void refresh();
      }
    });
  const list = found && (
    <>
      <small>Each tried on its own copy, {when(found.compared_at)} UTC</small>
      <ol>
        {found.options.map((option, index) => {
          const result = optionResult(option);
          const works = option.simulation?.verdict === "recovers";
          return (
            <li
              key={option.command}
              data-best={(index === 0 && works) || undefined}
            >
              <Tag tone={result.tone}>{result.label}</Tag>
              <strong>{option.title}</strong>
              <p>{result.detail}</p>
              {option.command === current ? (
                <small>
                  {open ? "This is the suggested fix now." : item.proposed_action?.status === "approved"
                      ? "This one was used."
                      : "This one was on the case."}
                </small>
              ) : (
                open &&
                reviewer &&
                option.simulation && (
                  <button
                    className="control"
                    disabled={Boolean(busy)}
                    aria-label={`Use this fix: ${option.title}`}
                    onClick={() =>
                      act(option.command, () =>
                        api.chooseFix(item.id, option.command),
                      )
                    }
                  >
                    {busy === option.command ? "Switching…" : "Use this fix"}
                  </button>
                )
              )}
            </li>
          );
        })}
      </ol>
      {found.left_out.map((line) => (
        <small key={line}>Not tried. {line}.</small>
      ))}
    </>
  );
  // Once a fix has run or was blocked, the list is only a record.
  if (!open)
    return (
      <details className="more">
        <summary>Fixes compared ({found?.options.length})</summary>
        <div className="fix-options">{list}</div>
      </details>
    );
  return (
    <div className="fix-options">
      {found && <strong>Fixes compared</strong>}
      {list}
      {reviewer && (
        <button
          className="control"
          disabled={Boolean(busy)}
          onClick={() => act("compare", () => api.compareFixes(item.id))}
        >
          {busy === "compare"
            ? "Trying each fix…"
            : found
              ? "Compare again"
              : "Compare fixes"}
        </button>
      )}
      <Problem>{error}</Problem>
    </div>
  );
}
