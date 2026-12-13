"use client";

import { useState } from "react";
import { checkAnswer } from "@/lib/evidence.mjs";
import { askIncident } from "@/api";

const STARTER_QUESTIONS = [
  "Why is this the root cause and not the alerting service?",
  "Which exhibits support the leading diagnosis?",
  "What happens if we approve the proposed fix?",
];

export default function CaseCopilot({ sources, incidentId, letters, selectedExhibitId, onSelectExhibit, disabled }) {
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [history, setHistory] = useState([]);

  const ask = async (text) => {
    const q = (text ?? question).trim();
    if (q.length < 2 || busy || disabled) return;
    setBusy(true);
    setError(null);
    if (!text) setQuestion("");
    try {
      const res = await askIncident(incidentId, q);
      setHistory((prev) => [...prev, { question: q, ...checkAnswer(res, sources) }]);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="ex-panel rounded-xl p-4 sm:p-5 space-y-3.5" aria-labelledby="copilot-heading">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 id="copilot-heading" className="text-sm font-semibold text-foreground">
            Ask Exhibit Copilot
          </h3>
          <p className="text-xs text-muted">
            Gemini reads case summaries. Check each answer against the linked records. Matching IDs alone cannot prove a claim.
          </p>
        </div>
        <span className="ex-well px-2 py-0.5 rounded text-label font-mono text-ice">
          CASE SOURCES · {sources.size}
        </span>
      </div>

      <div className="flex flex-wrap gap-1.5">
        {STARTER_QUESTIONS.map((q) => (
          <button
            key={q}
            type="button"
            disabled={busy || disabled}
            onClick={() => ask(q)}
            className="ex-btn px-2.5 py-1 rounded-md text-caption text-copy"
          >
            {q}
          </button>
        ))}
      </div>

      {history.length > 0 && (
        <div className="ex-well rounded-lg p-3 space-y-3 max-h-72 overflow-y-auto">
          {[...history].reverse().map((item, idx) => (
            <div key={idx} className="space-y-1.5 pb-2.5 border-b border-line last:border-0 last:pb-0">
              <div className="text-xs font-semibold text-ice">Q: {item.question}</div>
              {item.warning && <p role="status" className="text-xs text-warning">{item.warning}</p>}
              {item.answer && <p className="text-sm text-copy leading-relaxed">{item.answer}</p>}
              {item.cited.map(id => (
                <p key={id} className="text-xs text-muted [overflow-wrap:anywhere]">
                  <strong className="text-ice">{id} · </strong>{sources.get(id)?.summary || "Summary unavailable"}
                </p>
              ))}
              {item.cited?.length > 0 && (
                <div className="flex flex-wrap gap-1.5 pt-0.5">
                  {item.cited.map((exId) => (
                    <button
                      key={exId}
                      type="button"
                      onClick={() => onSelectExhibit?.(exId, { label: "Copilot question", ids: item.cited, text: item.question })}
                      className={`ex-btn px-2 py-0.5 rounded text-label font-mono font-semibold ${
                        selectedExhibitId === exId ? "ex-btn-primary" : ""
                      }`}
                    >
                      {letters?.get(exId) ? `${letters.get(exId)} ${exId}` : exId}
                    </button>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {error && (
        <div className="ex-well rounded-md px-3 py-2 text-xs font-mono text-critical border border-[#7f1d1d]">
          {error}
        </div>
      )}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          ask();
        }}
        className="flex flex-col sm:flex-row gap-2"
      >
        <input
          type="text" aria-label="Ask about case evidence" minLength={2} maxLength={1000}
          value={question}
          disabled={busy || disabled}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder={disabled ? "Requires findings and collected evidence…" : "Ask a question about this incident…"}
          className="ex-well min-w-0 flex-1 px-3 py-2 rounded-md text-xs text-foreground focus:outline-none focus:border-[#6366f1]"
        />
        <button
          type="submit"
          disabled={busy || disabled || question.trim().length < 2}
          className="ex-btn ex-btn-primary px-4 py-2 rounded-md text-xs font-semibold shrink-0"
        >
          {busy ? "Thinking…" : "Ask"}
        </button>
      </form>
    </section>
  );
}
