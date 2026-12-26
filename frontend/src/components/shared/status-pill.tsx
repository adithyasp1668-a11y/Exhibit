import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  HelpCircle,
  Loader2,
  ShieldAlert,
  XCircle,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import type { EvidenceStatus, ServiceState } from "@/types/contracts";

type DisplayState =
  | ServiceState
  | EvidenceStatus
  | "pending"
  | "approved"
  | "blocked"
  | "live"
  | "connecting";

const STATE_CONFIG: Record<
  DisplayState,
  {
    label: string;
    variant: "success" | "warning" | "destructive" | "info" | "outline" | "secondary";
    icon: typeof CheckCircle2;
  }
> = {
  healthy: { label: "Healthy", variant: "success", icon: CheckCircle2 },
  ok: { label: "OK", variant: "success", icon: CheckCircle2 },
  live: { label: "Live", variant: "success", icon: CheckCircle2 },
  approved: { label: "Approved", variant: "success", icon: CheckCircle2 },
  degraded: { label: "Degraded", variant: "warning", icon: AlertTriangle },
  stale: { label: "Stale", variant: "warning", icon: Clock },
  pending: { label: "Pending", variant: "warning", icon: Clock },
  connecting: { label: "Connecting", variant: "info", icon: Loader2 },
  unavailable: { label: "Unavailable", variant: "destructive", icon: XCircle },
  blocked: { label: "Blocked", variant: "destructive", icon: ShieldAlert },
  empty: { label: "No data", variant: "secondary", icon: HelpCircle },
  unknown: { label: "Unknown", variant: "outline", icon: HelpCircle },
};

/**
 * Accessible status indicator combining icon, text label, and color (§04).
 */
export function StatusPill({
  state,
  labelOverride,
}: {
  state: DisplayState;
  labelOverride?: string;
}) {
  const cfg = STATE_CONFIG[state] ?? STATE_CONFIG.unknown;
  const Icon = cfg.icon;
  return (
    <Badge variant={cfg.variant}>
      <Icon
        className={`size-3 ${state === "connecting" ? "animate-spin" : ""}`}
        aria-hidden="true"
      />
      <span>{labelOverride ?? cfg.label}</span>
    </Badge>
  );
}
