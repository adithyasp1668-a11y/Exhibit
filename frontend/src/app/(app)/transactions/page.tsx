import { CreditCard } from "lucide-react";
import { EmptyState } from "@/components/shared/empty-state";

export default function TransactionsPage() {
  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Transactions</h1>
        <p className="mt-1 text-xs text-muted-foreground">
          Paid orders affected by incidents, shipping evidence, receipt references, exposure per currency, and retry eligibility.
        </p>
      </div>

      <EmptyState
        icon={CreditCard}
        title="No transaction events loaded"
        description="Connect to M2 GET /api/v1/transactions to inspect receipt references, pre-dispatch rejections, manual-review cases, and per-order event timelines."
      />
    </div>
  );
}
