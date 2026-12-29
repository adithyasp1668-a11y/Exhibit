import type { IntakePermission } from "../v2/types";
import type { Tone } from "./cases";

export type ApiKey = {
  id: string;
  source: string;
  environment?: string;
  permissions?: IntakePermission[];
  /** The first characters, to recognise a key. The rest is never sent again. */
  hint: string;
  status: "active" | "expired" | "revoked";
  created_by: string;
  created_at: string;
  expires_at: string | null;
  last_used_at: string | null;
  revoked_by: string | null;
  revoked_at: string | null;
};
export type CreatedKey = ApiKey & { key: string };

/** Keys from before scoped intake worked in default with both permissions. */
export function replacementScope(key: ApiKey): { environment: string; permissions: IntakePermission[] } {
  return {
    environment: key.environment ?? "default",
    permissions: key.permissions ?? ["events", "service_snapshots"],
  };
}

/** Values are days. An empty value means the key never expires. */
export const LIFETIMES = [
  { value: "30", label: "30 days" },
  { value: "90", label: "90 days" },
  { value: "365", label: "1 year" },
  { value: "", label: "Never" },
];

/** What is wrong with a system name, or nothing. The backend applies the same rule. */
export function nameProblem(name: string): string | undefined {
  if (!name) return "Enter a name for the system.";
  if (!/^[a-z][a-z0-9_-]{0,63}$/.test(name))
    return "Start with a lowercase letter. Then use only lowercase letters, numbers, - and _, up to 64 in total.";
}

const WEEK = 7 * 24 * 3600 * 1000;

export function keyState(
  key: ApiKey,
  now = Date.now(),
): { tone: Tone; label: string } {
  if (key.status === "revoked") return { tone: "quiet", label: "Revoked" };
  const left = key.expires_at ? Date.parse(key.expires_at) - now : Infinity;
  if (key.status === "expired" || left <= 0)
    return { tone: "bad", label: "Expired" };
  if (left < WEEK) return { tone: "act", label: "Expires soon" };
  return { tone: "good", label: "Active" };
}
