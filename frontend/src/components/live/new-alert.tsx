"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/live/client";
import { Problem } from "./bits";
import { useAction, useLive } from "./provider";

const KINDS = [
  {
    label: "Slow responses",
    name: "HighLatency",
    metric: "http_request_duration_p95_ms",
    threshold: "> 250ms for 2m",
  },
  {
    label: "Failed requests",
    name: "HighErrorRate",
    metric: "error_rate_pct",
    threshold: "> 5% for 1m",
  },
  {
    label: "Running out of memory",
    name: "MemoryNearLimit",
    metric: "container_memory_working_set_mb",
    threshold: "> 220MB for 1m",
  },
  {
    label: "Keeps restarting",
    name: "PodRestarts",
    metric: "kube_pod_container_status_restarts_total",
    threshold: ">= 2 in 5m",
  },
];

/** Opens an incident by hand, for a problem no alert has caught. */
export function NewAlert({ onDone }: { onDone: () => void }) {
  const { put, cases } = useLive();
  const router = useRouter();
  const { busy, error, run, setError } = useAction();
  const [service, setService] = useState("");
  const [kind, setKind] = useState(0);
  const [threshold, setThreshold] = useState(KINDS[0].threshold);
  const [observed, setObserved] = useState("");
  const [severity, setSeverity] = useState("critical");
  const [summary, setSummary] = useState("");
  const known = [
    ...new Set(
      (cases ?? []).flatMap((item) => [
        item.service,
        ...item.tool_log.flatMap((step) =>
          (step.edges ?? []).flatMap((edge) => [edge.caller, edge.callee]),
        ),
      ]),
    ),
  ].sort();

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const name = service.trim();
    if (!/^[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?$/.test(name))
      return setError(
        "Enter the service name in small letters, like checkoutservice.",
      );
    if (!threshold.trim()) return setError("Enter the limit it went over.");
    const chosen = KINDS[kind];
    await run("create", async () => {
      const created = await api.createAlert({
        alert_name:
          name.replace(/(^|-)([a-z0-9])/g, (_, _dash, letter: string) =>
            letter.toUpperCase(),
          ) + chosen.name,
        service: name,
        metric: chosen.metric,
        threshold: threshold.trim(),
        observed_value: observed.trim() || "over the limit",
        severity,
        summary: summary.trim() || null,
        firing_time: new Date().toISOString(),
      });
      put(created);
      onDone();
      router.push(`/incidents/${created.id}`);
    });
  }

  return (
    <form className="stack" onSubmit={submit} noValidate>
      <label className="field">
        Which service?
        <input
          list="known-services"
          autoCapitalize="none"
          spellCheck={false}
          placeholder="checkoutservice"
          value={service}
          onChange={(event) => setService(event.target.value)}
        />
        <datalist id="known-services">
          {known.map((name) => (
            <option key={name} value={name} />
          ))}
        </datalist>
      </label>
      <label className="field">
        What is wrong?
        <select
          value={kind}
          onChange={(event) => {
            const next = Number(event.target.value);
            setKind(next);
            setThreshold(KINDS[next].threshold);
          }}
        >
          {KINDS.map((option, index) => (
            <option key={option.name} value={index}>
              {option.label}
            </option>
          ))}
        </select>
      </label>
      <div className="field-pair">
        <label className="field">
          Limit
          <input
            value={threshold}
            onChange={(event) => setThreshold(event.target.value)}
          />
        </label>
        <label className="field">
          Measured (optional)
          <input
            value={observed}
            onChange={(event) => setObserved(event.target.value)}
          />
        </label>
      </div>
      <label className="field">
        How serious?
        <select
          value={severity}
          onChange={(event) => setSeverity(event.target.value)}
        >
          <option value="critical">Critical</option>
          <option value="high">High</option>
          <option value="warning">Warning</option>
        </select>
      </label>
      <label className="field">
        What did people notice? (optional)
        <textarea
          rows={2}
          maxLength={500}
          value={summary}
          onChange={(event) => setSummary(event.target.value)}
        />
      </label>
      <Problem>{error}</Problem>
      <button className="solid-link" disabled={Boolean(busy)}>
        {busy ? "Opening…" : "Open incident"}
      </button>
    </form>
  );
}
