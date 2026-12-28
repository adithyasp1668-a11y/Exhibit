/**
 * Formatting helpers adhering to Exhibit Integration Spec v1.0 (§09).
 * - Display UTC timestamps explicitly.
 * - Never sum minor units across different currencies.
 * - Durations are always in milliseconds.
 */

export function formatUtcTimestamp(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return `${date.toISOString().replace("T", " ").slice(0, 19)} UTC`;
}

export function formatDurationMs(ms: number | null | undefined): string {
  if (ms === null || ms === undefined || Number.isNaN(ms)) return "—";
  if (ms < 1000) return `${Math.round(ms)} ms`;
  return `${(ms / 1000).toFixed(2)} s`;
}

export function formatMinorCurrency(
  amountMinor: number | null | undefined,
  currency: string,
): string {
  if (amountMinor === null || amountMinor === undefined) return "Unknown";
  try {
    const formatter = new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: currency.toUpperCase(),
    });
    const digits = formatter.resolvedOptions().maximumFractionDigits ?? 2;
    return formatter.format(amountMinor / 10 ** digits);
  } catch {
    return `${amountMinor} minor units (${currency})`;
  }
}

export function isSampleStale(
  lastSampleAt: string | null | undefined,
  maxAgeSeconds = 60,
): boolean {
  if (!lastSampleAt) return true;
  const ts = Date.parse(lastSampleAt);
  if (Number.isNaN(ts)) return true;
  return Date.now() - ts > maxAgeSeconds * 1000;
}

export function shortId(id: string | null | undefined, length = 8): string {
  if (!id) return "—";
  return id.length > length ? `${id.slice(0, length)}…` : id;
}
