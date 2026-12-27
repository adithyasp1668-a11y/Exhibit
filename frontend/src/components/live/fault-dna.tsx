"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, Check, Fingerprint } from "lucide-react";
import { Blank, Heading, Panel } from "@/components/workspace/common";
import {
  alertTitle,
  causeLabel,
  evidenceIds,
  plainCauses,
  stepLabel,
} from "@/lib/live/cases";
import type { Case } from "@/lib/live/types";
import { LinkBadge, Tag, Waiting } from "./bits";
import { useLive } from "./provider";

/** Which piece of evidence speaks for which possible cause. */
function Matrix({ item }: { item: Case }) {
  const cites = (rank: number, id: string) =>
    item.causes
      .find((cause) => cause.rank === rank)!
      .claims.some((claim) => claim.exhibits.includes(id));
  const ids = evidenceIds(item);
  const used = ids.filter((id) =>
    item.causes.some((cause) => cites(cause.rank, id)),
  );
  return (
    <>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Evidence</th>
              {item.causes.map((cause) => (
                <th key={cause.rank}>
                  {cause.service}: {causeLabel(cause.cause_type).toLowerCase()}{" "}
                  ({Math.round(cause.confidence * 100)}%)
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {used.map((id) => {
              const step = item.tool_log.find((s) => s.exhibits.includes(id));
              return (
                <tr key={id}>
                  <td className="case-link">
                    <strong>{step ? stepLabel(step) : id}</strong>
                    <small>
                      {id}: {step?.summary ?? "Cited as evidence"}
                    </small>
                  </td>
                  {item.causes.map((cause) => (
                    <td key={cause.rank}>
                      {cites(cause.rank, id) ? (
                        <Tag tone="good">Points here</Tag>
                      ) : (
                        "—"
                      )}
                    </td>
                  ))}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="quiet-note">
        {ids.length - used.length} of {ids.length} pieces of evidence were
        collected but don’t back any cause.
      </p>
    </>
  );
}

export function FaultDna({ id }: { id?: string }) {
  const { cases } = useLive();
  const router = useRouter();
  const known = cases?.filter((item) => item.causes.length) ?? [];
  const item = id ? cases?.find((other) => other.id === id) : known[0];
  const lead = item?.causes[0];
  const check = item?.adversarial_check;
  return (
    <>
      <Heading
        title="Possible causes"
        description="The evidence behind a cause, side by side."
      >
        {known.length > 0 && (
          <select
            aria-label="Incident"
            value={item?.id ?? ""}
            onChange={(event) =>
              router.replace(
                `/fault-dna?incident=${encodeURIComponent(event.target.value)}`,
              )
            }
          >
            {item && !lead && (
              <option value={item.id}>{alertTitle(item.alert_name)}</option>
            )}
            {known.map((other) => (
              <option key={other.id} value={other.id}>
                {alertTitle(other.alert_name)} ({other.id.slice(-6)})
              </option>
            ))}
          </select>
        )}
      </Heading>
      <section className="dna-banner">
        <Fingerprint aria-hidden="true" strokeWidth={0.8} />
        <div>
          <h2>
            {lead
              ? `${lead.service}: ${causeLabel(lead.cause_type).toLowerCase()}`
              : "No fault chosen"}
          </h2>
          <p>
            {lead
              ? lead.summary
              : "Every fault leaves a pattern. Finish an investigation to see one."}
          </p>
          <Link
            className="text-link"
            href={item ? `/incidents/${item.id}` : "/incidents"}
          >
            <ArrowLeft size={15} />{" "}
            {item ? "Back to the incident" : "Open incidents"}
          </Link>
        </div>
      </section>
      <Panel title="Evidence for each cause" action={<LinkBadge />}>
        {item && lead ? (
          <Matrix item={item} />
        ) : cases && id ? (
          <Blank icon={Fingerprint} title="No cause found yet">
            This incident has no cause to compare evidence against.
          </Blank>
        ) : (
          <Waiting title="Nothing to compare yet">
            Finish an investigation first.
          </Waiting>
        )}
      </Panel>
      {item && lead && (
        <div className="details-list">
          <details open>
            <summary>Second check</summary>
            <p>
              {check ? (
                <>
                  {check.status === "passed" && (
                    <Check size={14} aria-hidden="true" />
                  )}{" "}
                  {plainCauses(check.note)}
                </>
              ) : (
                "No second check was made for this cause."
              )}
            </p>
          </details>
          <details open={item.similar_incidents.length > 0}>
            <summary>Seen before ({item.similar_incidents.length})</summary>
            {item.similar_incidents.length ? (
              <ul className="plain-list">
                {item.similar_incidents.map((other) => (
                  <li key={other.id}>
                    <Link className="text-link" href={`/incidents/${other.id}`}>
                      {other.service}:{" "}
                      {causeLabel(other.cause_type).toLowerCase()}
                    </Link>
                    <span>{other.summary}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p>No confirmed incident looks like this one.</p>
            )}
          </details>
        </div>
      )}
    </>
  );
}
