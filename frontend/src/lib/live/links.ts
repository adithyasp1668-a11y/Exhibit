import type { Tone } from "./cases";

/** One entry of GET /api/incidents/{id}/links (backend/app/linking.py). */
export interface RelatedIncident {
  incident_id: string;
  alert_name: string;
  service: string;
  status: string;
  firing_time: string;
  state: "linked" | "suggested" | "unlinked";
  why: string[];
  /** The suspected common cause. Null when the records don't show one. */
  change: {
    service: string;
    setting: string;
    before: string;
    after: string;
    revision: number;
    changed_at: string;
  } | null;
  records: { incident_id: string; exhibit_id: string }[];
  /** Null when no reviewer has decided. */
  decided_by: string | null;
  reason: string | null;
}

/** Says who made the link, so Exhibit's own guess never reads as a person's decision. */
export function linkState(
  item: Pick<RelatedIncident, "state" | "decided_by">,
): [Tone, string] {
  if (item.state === "unlinked") return ["quiet", "Not related"];
  if (item.state === "suggested") return ["wait", "Possibly related"];
  return item.decided_by
    ? ["good", "Same cause"]
    : ["act", "Likely the same cause"];
}

/** The decisions that would change something. */
export const linkChoices = (state: RelatedIncident["state"]) =>
  [
    { decision: "link", label: "Same cause" },
    { decision: "unlink", label: "Not related" },
  ].filter(({ decision }) =>
    state === "suggested"
      ? true
      : decision === (state === "linked" ? "unlink" : "link"),
  );
