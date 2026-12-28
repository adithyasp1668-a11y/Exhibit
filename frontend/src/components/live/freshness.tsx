import { Archive, Radio, WifiOff } from "lucide-react";
import { formatUtcTimestamp } from "@/lib/format";

const KINDS = {
  live: { icon: Radio, label: "Live" },
  history: { icon: Archive, label: "History" },
  stale: { icon: WifiOff, label: "Out of date" },
};

/**
 * Says whether something still changes. Live values refresh by themselves,
 * history is a finished record, and out of date means the last refresh failed.
 */
export function Freshness({
  kind,
  at,
  children,
}: {
  kind: keyof typeof KINDS;
  /** When the values were read. */
  at?: string | null;
  children?: string;
}) {
  const { icon: Icon, label } = KINDS[kind];
  return (
    <span className="freshness" data-kind={kind}>
      <Icon size={13} aria-hidden="true" />
      <strong>{label}</strong>
      {children && <span>{children}</span>}
      {at && (
        <time dateTime={at}>
          {kind === "stale" ? "last read" : "read"} {formatUtcTimestamp(at)}
        </time>
      )}
    </span>
  );
}
