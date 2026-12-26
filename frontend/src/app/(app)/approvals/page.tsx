import { ShieldCheck } from "lucide-react";
import { EmptyState } from "@/components/shared/empty-state";

export default function ApprovalsPage() {
  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Approvals &amp; Lab</h1>
        <p className="mt-1 text-xs text-muted-foreground">
          Separated dry-run preview, approve, block, and execute controls with exact scope, parameters, expiry, and audit trail.
        </p>
      </div>

      <EmptyState
        icon={ShieldCheck}
        title="No pending actions"
        description="All cluster changes, fault injections, restorations, and shipping-only retries require explicit preview and human approval via M2 /api/v1/actions."
      />
    </div>
  );
}
