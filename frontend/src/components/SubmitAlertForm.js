"use client";

import { useState } from "react";
import { IS_MOCK_MODE, submitAlert } from "@/api";
import { ALERT_PRESETS, BOUTIQUE_SERVICES } from "@/lib/constants";
import { generatedName, validateAlert } from "@/lib/alerts.mjs";
import { Button, Field, Overlay } from "./Controls";

const initial = { ...ALERT_PRESETS[0], service: "productcatalogservice", severity: "critical", summary: "" };

export default function SubmitAlertForm({ onCancel, onCreated }) {
  const [draft, setDraft] = useState(initial);
  const [name, setName] = useState(null);
  const [run, setRun] = useState(false);
  const [checked, setChecked] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const automatic = generatedName(draft.service, draft.alert_name);
  const { payload, errors } = validateAlert({ ...draft, alert_name: name ?? automatic });

  function edit(patch) {
    setDraft(prev => ({ ...prev, ...patch }));
    setError("");
  }

  async function submit(event) {
    event.preventDefault();
    if (busy) return;
    setChecked(true);
    const first = Object.keys(errors)[0];
    if (first) {
      event.currentTarget.elements.namedItem(first)?.focus();
      return;
    }
    setBusy(true);
    setError("");
    try {
      const created = await submitAlert({ ...payload, firing_time: new Date().toISOString() });
      onCreated(created, run);
    } catch (err) {
      setError(err.status === 422 ? "The backend rejected this alert. Check the service and alert name." :
        "Could not confirm creation. Check the inbox before retrying to avoid a duplicate.");
      setBusy(false);
    }
  }

  function field(key, label, props = {}) {
    const message = checked && errors[key];
    return (
      <div className="min-w-0">
        <label htmlFor={key} className="block text-xs text-copy mb-1">{label}</label>
        <Field id={key} name={key} value={key === "alert_name" ? name ?? automatic : draft[key]}
          onChange={event => {
            if (key === "alert_name") { setName(event.target.value); setError(""); }
            else edit({ [key]: event.target.value });
          }}
          aria-invalid={Boolean(message)} aria-describedby={message ? key + "-error" : undefined}
          className="aria-invalid:border-critical" {...props} />
        {message && <p id={key + "-error"} role="alert" className="text-critical text-xs mt-1">{message}</p>}
      </div>
    );
  }

  return (
    <Overlay label="Create incident" onDismiss={() => { if (!busy) onCancel(); }}>
      <form noValidate onSubmit={submit} className="ex-panel rounded-2xl p-4 sm:p-6 text-sm" aria-busy={busy}>
        <fieldset disabled={busy} className="min-w-0 space-y-4">
          <header className="flex items-start justify-between gap-3">
            <div>
              <p className="text-ice font-mono text-xs uppercase tracking-wider">{IS_MOCK_MODE ? "Sample data" : "Manual alert"}</p>
              <h2 className="text-xl font-semibold mt-1">Create incident</h2>
            </div>
            <Button aria-label="Close form" className="min-h-11" onClick={onCancel}>✕</Button>
          </header>
          <fieldset className="min-w-0">
            <legend className="text-xs text-copy mb-2">Alert preset</legend>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              {ALERT_PRESETS.map(preset => (
                <Button key={preset.id} aria-pressed={draft.id === preset.id} className="min-h-11"
                  tone={draft.id === preset.id ? "primary" : "neutral"} onClick={() => edit(preset)}>
                  {preset.label}
                </Button>
              ))}
            </div>
            <p className="mt-2 text-xs text-muted">Presets replace the metric, threshold and observed value with examples. Check them before submitting.</p>
          </fieldset>
          <div className="grid sm:grid-cols-2 gap-3">
            {field("service", "Service", { required: true, list: "known-services", autoCapitalize: "none", spellCheck: false })}
            <datalist id="known-services">{BOUTIQUE_SERVICES.map(svc => <option key={svc} value={svc} />)}</datalist>
            <div>
              {field("alert_name", "Alert name", { required: true })}
              {name !== null && <button type="button" className="text-ice mt-1 text-xs" onClick={() => setName(null)}>Use generated name</button>}
            </div>
            {field("metric", "Metric", { required: true })}
            {field("severity", "Severity", { as: "select", children: ["critical", "high", "warning"].map(s => <option key={s}>{s}</option>) })}
            {field("threshold", "Threshold", { required: true })}
            {field("observed_value", "Observed value (optional)", { placeholder: "Threshold exceeded" })}
          </div>
          {field("summary", "Summary (optional)", { placeholder: "What did customers experience?" })}
          <label className="flex gap-3 items-start ex-well rounded-xl p-3 cursor-pointer">
            <input type="checkbox" className="mt-1 size-4 shrink-0 accent-blue-500" checked={run} onChange={e => setRun(e.target.checked)} />
            <span>Start investigation immediately
              <span className="block text-xs text-muted">{IS_MOCK_MODE ? "Uses the browser simulator." : "This may use Gemini tokens."} Remediation requires a separate decision.</span>
            </span>
          </label>
          {error && <p role="alert" className="text-critical">{error}</p>}
          <div className="flex flex-wrap justify-end gap-2">
            <Button className="min-h-11" onClick={onCancel}>Cancel</Button>
            <Button className="min-h-11" type="submit" tone="primary" busy={busy}>
              {busy ? "Creating…" : run ? "Create and investigate" : "Create incident"}
            </Button>
          </div>
        </fieldset>
      </form>
    </Overlay>
  );
}
