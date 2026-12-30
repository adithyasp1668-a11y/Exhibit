"use client";
import { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/live/client";
import { Problem } from "./bits";
import { useAction, useLive } from "./provider";

const KINDS = [
  { label: "Other or unsure", name: "ManualReport", metric: "", threshold: "" },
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
export function NewAlert({ onDone }: { onDone?: () => void }) {
  const { put, cases, link, refresh, config } = useLive();
  const serviceField = useRef<HTMLInputElement>(null);
  const router = useRouter();
  const { busy, error, run, setError } = useAction();
  const [kind, setKind] = useState(0);
  const [time, setTime] = useState("");
  const [title, setTitle] = useState("");
  const [summary, setSummary] = useState("");
  const [saved, setSaved] = useState("");
  const submitting = useRef(false);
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

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current || link !== "online") return;
    const fields = new FormData(event.currentTarget);
    const read = (key: string) => String(fields.get(key) ?? "").trim();
    const service = read("service");
    if (!/^[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?$/.test(service))
      return setError(
        "Use the exact service name, like checkoutservice. Use lowercase letters and numbers, with hyphens only between them.",
      );
    if (!summary.trim()) return setError("Describe what failed.");
    const at = read("time") ? new Date(read("time")) : new Date();
    if (!Number.isFinite(at.getTime()) || at.getTime() > Date.now())
      return setError("Choose a valid time in the past.");
    const investigate =
      (event.nativeEvent as SubmitEvent).submitter?.getAttribute("value") ===
      "investigate";
    submitting.current = true;
    await run("create", async () => {
      const created = await api.createAlert({
        alert_name:
          title.trim() || summary.trim().split(/\r?\n/)[0].slice(0, 120),
        service,
        metric: read("metric") || "manual_report",
        threshold: read("threshold") || "Not specified",
        observed_value: read("observed") || "Not measured",
        severity: read("severity"),
        summary: summary.trim(),
        firing_time: at.toISOString(),
      });
      put(created);
      setSaved(created.id);
      if (investigate) put(await api.investigate(created.id));
      onDone?.();
      router.push("/incidents/" + encodeURIComponent(created.id));
    });
    submitting.current = false;
  }
  if (saved)
    return (
      <div className="stack" role="status">
        <strong>Incident saved</strong>
        <Problem>{error}</Problem>
        {error && (
          <p>Check the case status before starting another investigation.</p>
        )}
        <button
          className="solid-link"
          onClick={() => {
            onDone?.();
            router.push("/incidents/" + encodeURIComponent(saved));
          }}
        >
          Open incident
        </button>
      </div>
    );

  return (
    <form className="report-compose" onSubmit={submit}>
      {config?.data_source === "simulated" && config.repositories?.["customworks-checkout"]?.toLowerCase() === "arnavpaniya/customworks" && (
        <div className="report-help">
          <button type="button" className="text-link" disabled={!!busy || !!summary || !!title}
            onClick={() => {
              if (serviceField.current) serviceField.current.value = "customworks-header-lab";
              setTime("");
              setKind(0);
              setTitle("Practice replay · Checkout refused with HTTP 400");
              setSummary("Replay of one isolated CustomWorks POST /api/orders/checkout. A valid cart returned HTTP 400. Check the recorded response and source, propose a caller fix and a retry test. No live traffic.");
            }}>Load CustomWorks checkout replay</button>
          <p>One recorded test request. No live orders. Choose Report &amp; investigate to analyze it.</p>
        </div>
      )}
      <label className="report-help">
        What happened and who was affected?
        <textarea
          aria-label="Failure report"
          required
          maxLength={2000}
          rows={3}
          placeholder="Example: Since 2 pm, shoppers see an error when they tap Pay."
          value={summary}
          onChange={(e) => setSummary(e.target.value)}
        />
      </label>
      <div className="report-fields">
        <label>
          Affected service
          <input
            name="service"
            ref={serviceField}
            list="known-services"
            required
            maxLength={63}
            autoCapitalize="none"
            spellCheck={false}
            placeholder="checkoutservice"
          />
        </label>
        <datalist id="known-services">
          {known.map((name) => (
            <option key={name} value={name} />
          ))}
        </datalist>
        <label>
          How urgent is it?
          <select name="severity" defaultValue="high">
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="warning">Warning</option>
          </select>
        </label>
        <label>
          What did you notice?
          <select
            value={kind}
            onChange={(e) => setKind(Number(e.target.value))}
          >
            {KINDS.map((option, i) => (
              <option value={i} key={option.name}>
                {option.label}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="report-help">
        <p>
          Use the service name from the alert or service map. Start typing to
          see known names.
        </p>
        <p>
          Choose Critical if a key task is blocked for most users, High if some
          users are affected, or Warning if you only see early signs.
        </p>
      </div>
      <details key={kind} open={kind !== 0}>
        <summary>Optional details and measurements</summary>
        <div className="report-fields">
          <label>
            Title
            <input
              maxLength={200}
              placeholder="From description"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
          </label>
          <label>
            When you saw it (local time)
            <input
              type="datetime-local"
              name="time"
              value={time}
              onChange={(e) => setTime(e.target.value)}
            />
          </label>
          <label>
            What you measured
            <input
              name="metric"
              defaultValue={KINDS[kind].metric}
              placeholder="Metric or event"
            />
          </label>
          <label>
            Alert triggers at
            <input name="threshold" defaultValue={KINDS[kind].threshold} />
          </label>
          <label>
            Actual reading
            <input name="observed" placeholder="e.g. 8%" />
          </label>
        </div>
      </details>
      <Problem>{error}</Problem>
      {link !== "online" && (
        <div className="connection-note" role="status">
          {link === "offline"
            ? "Offline · You can draft a report here. Connect to submit."
            : link === "signed-out"
              ? "You’re signed out · Sign in to submit."
              : "Connecting to the incident service…"}{" "}
          <button type="button" className="text-link" onClick={refresh}>
            Reconnect
          </button>
        </div>
      )}
      <p className="report-help">
        Both choices save an incident. Investigating looks for a cause. It won’t
        run a fix.
      </p>
      <div className="report-actions">
        <button
          className="text-link"
          value="save"
          disabled={!!busy || link !== "online"}
        >
          Save only
        </button>
        <button
          className="solid-link"
          value="investigate"
          disabled={!!busy || link !== "online"}
        >
          {busy ? "Submitting…" : "Report & investigate ↗"}
        </button>
      </div>
    </form>
  );
}
