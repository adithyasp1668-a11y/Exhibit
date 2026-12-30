"use client";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { Panel } from "@/components/workspace/common";
import { SOURCES, sourceStatus, when } from "@/lib/live/cases";
import { Problem, SignInFirst, Tag, Waiting } from "./bits";
import { useLive } from "./provider";
import { money, useLedger } from "./purchases";

/** Paid orders that were never completed. Nothing is estimated. */
export function MoneyAtRisk() {
  const { data, error, reviewer } = useLedger();
  return (
    <Panel
      title="Money at risk"
      action={
        <Link className="text-link" href="/transactions">
          Customer orders <ArrowRight size={14} />
        </Link>
      }
    >
      <div className="case-body">
        {!reviewer ? (
          <SignInFirst>Sign in to see paid orders that are stuck.</SignInFirst>
        ) : data ? (
          data.items.length ? (
            <>
              <dl className="facts">
                <div>
                  <dt>Paid but not completed ({data.currency})</dt>
                  <dd>{money(data.exposure_minor)}</dd>
                </div>
                <div>
                  <dt>Orders affected</dt>
                  <dd>
                    {data.affected} of {data.items.length}
                  </dd>
                </div>
              </dl>
              <p className="quiet-note">
                Added up from recorded test orders. Nothing is estimated.
              </p>
            </>
          ) : (
            <p className="quiet-note">
              No orders have been received, so there is nothing to add up.
            </p>
          )
        ) : error ? (
          <Problem>{error}</Problem>
        ) : (
          <p className="quiet-note">Loading…</p>
        )}
      </div>
    </Panel>
  );
}

export function SourceFreshness() {
  const { cases } = useLive();
  return (
    <Panel
      title="Data sources"
      action={
        <Link className="text-link" href="/integrations">
          Details <ArrowRight size={14} />
        </Link>
      }
    >
      {cases ? (
        <ul className="plain-list source-lines">
          {SOURCES.map(({ name, type }) => {
            const { state, answered } = sourceStatus(cases, name);
            return (
              <li key={name}>
                <strong>{name}</strong>
                <span>{type}</span>
                <Tag
                  tone={
                    { answered: "good", silent: "bad", unused: "quiet" }[
                      state
                    ] as "good" | "bad" | "quiet"
                  }
                >
                  {
                    {
                      answered: "Answered",
                      silent: "No answer",
                      unused: "Not used yet",
                    }[state]
                  }
                </Tag>
                <span>
                  {answered
                    ? `Last answered for the ${when(answered.firing_time)} UTC incident`
                    : "Has not answered yet"}
                </span>
              </li>
            );
          })}
        </ul>
      ) : (
        <Waiting title="Loading">Loading the data sources.</Waiting>
      )}
    </Panel>
  );
}
