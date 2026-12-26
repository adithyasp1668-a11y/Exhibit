"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { ExposureByCurrency } from "@/types/contracts";

/**
 * Recharts bar visualization of transaction exposure grouped by currency (§04, §09).
 * Currencies are plotted side-by-side and never summed together.
 */
export function ExposureChart({ data }: { data: ExposureByCurrency[] }) {
  if (data.length === 0) {
    return (
      <div className="flex h-[220px] items-center justify-center rounded-md border border-dashed border-border text-xs text-muted-foreground">
        No open transaction exposure reported.
      </div>
    );
  }

  const chartData = data.map((row) => ({
    currency: row.currency.toUpperCase(),
    incomplete: row.incomplete_count,
    uncertain: row.uncertain_count,
    eligible: row.eligible_count,
  }));

  return (
    <div className="h-[220px] w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={chartData} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
          <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="currency" stroke="var(--muted-foreground)" fontSize={12} tickLine={false} />
          <YAxis stroke="var(--muted-foreground)" fontSize={12} tickLine={false} allowDecimals={false} />
          <Tooltip
            contentStyle={{
              backgroundColor: "var(--popover)",
              border: "1px solid var(--border)",
              borderRadius: "6px",
              fontSize: "12px",
            }}
          />
          <Bar dataKey="incomplete" name="Incomplete" fill="var(--warning)" radius={[4, 4, 0, 0]} />
          <Bar dataKey="uncertain" name="Manual review" fill="var(--destructive)" radius={[4, 4, 0, 0]} />
          <Bar dataKey="eligible" name="Retry eligible" fill="var(--success)" radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
