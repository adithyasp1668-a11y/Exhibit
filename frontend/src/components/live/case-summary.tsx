"use client";
import Link from "next/link";
import { useSample } from "@/lib/live/sample";
import {
  causeLabel,
  failedRequests,
  plainCauses,
  sentence,
} from "@/lib/live/cases";
import type { Case, Cause, ServiceImpact } from "@/lib/live/types";
import { Problem, Tag } from "./bits";
import { EvidenceChips } from "./evidence";

const IMPACT: Record<ServiceImpact["status"], string> = {
  failing: "still failing",
  recovered: "working again",
  no_extra_failures: "no extra failures",
  no_data: "not measured",
};

export function CauseBlock({
  cause,
  onOpen,
}: {
  cause: Cause;
  onOpen: (id: string) => void;
}) {
  return (
    <article className="cause" data-lead={cause.rank === 1 || undefined}>
      <header>
        <h3>{cause.service}</h3>
        <span>
          {causeLabel(cause.cause_type)}, {Math.round(cause.confidence * 100)}%
          sure
        </span>
      </header>
      <p>{cause.summary}</p>
      <ul>
        {cause.claims.map((claim, index) => (
          <li key={index}>
            <p>
              {claim.text}
              {claim.status === "hypothesis" && <em> Not proven yet.</em>}
            </p>
            <EvidenceChips ids={claim.exhibits} onOpen={onOpen} />
          </li>
        ))}
      </ul>
    </article>
  );
}

export function CaseSummary({
  item,
  onOpen,
}: {
  item: Case;
  onOpen: (id: string) => void;
}) {
  const sample = useSample();
  const [lead, ...others] = item.causes;
  const failed = failedRequests(item);
  return (
    <div className="case-body">
      <dl className="facts">
        <div>
          <dt>Reported service</dt>
          <dd>{item.service}</dd>
        </div>
        <div>
          <dt>Measured</dt>
          <dd>{item.observed_value}</dd>
        </div>
        <div>
          <dt>Alert threshold</dt>
          <dd>{item.threshold}</dd>
        </div>
        <div>
          <dt>Failed requests</dt>
          <dd>{failed === null ? "—" : failed.toLocaleString("en-GB")}</dd>
        </div>
      </dl>
      {item.status === "failed" && (
        <Problem>{item.error ?? "The investigation stopped early."}</Problem>
      )}
      {item.status === "new" && (
        <p className="quiet-note">
          Nobody has looked into this yet. Start the investigation to find the
          cause.
        </p>
      )}
      {item.status === "investigating" && (
        <p className="quiet-note" role="status">
          Exhibit is gathering evidence. Each step appears as it happens.
        </p>
      )}
      {lead && item.decision_source && item.metrics && (
        <div className="decision">
          <strong>
            {item.decision_source === "memory"
              ? "Solved from memory, without AI"
              : sample
                ? "Sample AI answer, written in advance"
                : "Investigated with AI"}
          </strong>
          <p>
            {item.decision_source === "memory" && item.solved_like ? (
              <>
                The same failure was fixed in{" "}
                <Link
                  className="text-link"
                  href={`/incidents/${item.solved_like}`}
                >
                  {item.solved_like}
                </Link>
                . Exhibit suggests the fix that worked then.{" "}
              </>
            ) : (
              "No proven fix matched this failure. "
            )}
            AI requests: {item.metrics.api_requests}. Time to diagnosis:{" "}
            {item.metrics.time_to_diagnosis_s} s.
          </p>
        </div>
      )}
      {lead && (
        <section>
          <h2>
            {item.inconclusive ? "Best guess so far" : "Most likely cause"}
          </h2>
          <CauseBlock cause={lead} onOpen={onOpen} />
          {item.adversarial_check && (
            <p className="second-check">
              <Tag
                tone={
                  item.adversarial_check.status === "passed" ? "good" : "act"
                }
              >
                {item.adversarial_check.status === "passed"
                  ? "A second check supports this cause"
                  : "A second check found uncertainty"}
              </Tag>
              {plainCauses(item.adversarial_check.note)}
            </p>
          )}
        </section>
      )}
      {!lead &&
        ["diagnosed", "confirmed", "rejected"].includes(item.status) && (
          <p className="quiet-note">
            The evidence didn’t point to a cause. Check what is still unknown
            below, or investigate again.
          </p>
        )}
      {others.length > 0 && (
        <details className="more">
          <summary>Other possible causes ({others.length})</summary>
          {others.map((cause) => (
            <CauseBlock key={cause.rank} cause={cause} onOpen={onOpen} />
          ))}
        </details>
      )}
      {item.impact && item.impact.services.length > 0 && (
        <section>
          <h2>Who was affected</h2>
          <ul className="plain-list">
            {item.impact.services.map((service) => (
              <li key={service.service}>
                <strong>{service.service}</strong>
                <span>
                  {service.failed_requests
                    ? `${service.failed_requests.toLocaleString("en-GB")} failed requests, `
                    : ""}
                  {IMPACT[service.status]}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
      {item.unknowns.length > 0 && (
        <section>
          <h2>Still unknown</h2>
          <ul className="plain-list">
            {item.unknowns.map((text) => (
              <li key={text}>{sentence(text)}</li>
            ))}
          </ul>
        </section>
      )}
      {item.similar_incidents.length > 0 && (
        <section>
          <h2>Seen before</h2>
          <ul className="plain-list">
            {item.similar_incidents.map((other) => (
              <li key={other.id}>
                <Link className="text-link" href={`/incidents/${other.id}`}>
                  {other.service}: {causeLabel(other.cause_type).toLowerCase()}
                </Link>
                <span>{other.summary}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
