/**
 * Formatting helpers adhering to Exhibit Integration Spec v1.0 (§09).
 * - Display UTC timestamps explicitly.
 * - Never sum minor units across different currencies.
 */

export function formatUtcTimestamp(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return `${date.toISOString().replace("T", " ").slice(0, 19)} UTC`;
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
