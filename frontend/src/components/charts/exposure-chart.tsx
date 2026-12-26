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
          <CartesianGrid stroke="#27272a" strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="currency" stroke="#a1a1aa" fontSize={12} tickLine={false} />
          <YAxis stroke="#a1a1aa" fontSize={12} tickLine={false} allowDecimals={false} />
          <Tooltip
            contentStyle={{
              backgroundColor: "#111114",
              border: "1px solid #27272a",
              borderRadius: "6px",
              fontSize: "12px",
            }}
          />
          <Bar dataKey="incomplete" name="Incomplete" fill="#f59e0b" radius={[4, 4, 0, 0]} />
          <Bar dataKey="uncertain" name="Manual review" fill="#ef4444" radius={[4, 4, 0, 0]} />
          <Bar dataKey="eligible" name="Retry eligible" fill="#3b82f6" radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
