"use client";

import { useState } from "react";
import { askIncident } from "@/api";

const STARTER_QUESTIONS = [
  "Why is this the root cause and not the alerting service?",
  "What evidence proves this diagnosis?",
  "What happens if we approve the proposed fix?",
];

export default function CaseCopilot({ incidentId, letters, selectedExhibitId, onSelectExhibit, disabled }) {
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [history, setHistory] = useState([]);

  const ask = async (text) => {
    const q = (text ?? question).trim();
    if (!q || busy || disabled) return;
    setBusy(true);
    setError(null);
    if (!text) setQuestion("");
    try {
      const res = await askIncident(incidentId, q);
      setHistory((prev) => [...prev, { question: q, ...res }]);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="skeuo-panel rounded-xl p-4 sm:p-5 space-y-3.5" aria-labelledby="copilot-heading">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 id="copilot-heading" className="text-sm font-semibold text-[#eceef2]">
            Ask Exhibit Copilot
          </h3>
          <p className="text-xs text-[#9aa2b1]">
            Ask follow-up questions in plain English. Answers cite only verified exhibits from this case.
          </p>
        </div>
        <span className="skeuo-well px-2 py-0.5 rounded text-[10px] font-mono text-[#93c5fd]">
          EVIDENCE-GROUNDED
        </span>
      </div>

      <div className="flex flex-wrap gap-1.5">
        {STARTER_QUESTIONS.map((q) => (
          <button
            key={q}
            type="button"
            disabled={busy || disabled}
            onClick={() => ask(q)}
            className="skeuo-btn px-2.5 py-1 rounded-md text-[11px] text-[#cbd2dd]"
          >
            {q}
          </button>
        ))}
      </div>

      {history.length > 0 && (
        <div className="skeuo-well rounded-lg p-3 space-y-3 max-h-72 overflow-y-auto">
          {history.map((item, idx) => (
            <div key={idx} className="space-y-1.5 pb-2.5 border-b border-[#1e2433] last:border-0 last:pb-0">
              <div className="text-xs font-semibold text-[#93c5fd]">Q: {item.question}</div>
              <p className="text-xs text-[#e2e5ea] leading-relaxed">{item.answer}</p>
              {item.cited_exhibits?.length > 0 && (
                <div className="flex flex-wrap gap-1.5 pt-0.5">
                  {item.cited_exhibits.map((exId) => (
                    <button
                      key={exId}
                      type="button"
                      onClick={() => onSelectExhibit?.(exId)}
                      className={`skeuo-btn px-2 py-0.5 rounded text-[10px] font-mono font-semibold ${
                        selectedExhibitId === exId ? "skeuo-btn-primary" : ""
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
        <div className="skeuo-well rounded-md px-3 py-2 text-xs font-mono text-[#fca5a5] border border-[#7f1d1d]">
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
          type="text"
          value={question}
          disabled={busy || disabled}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder={disabled ? "Run investigation first to ask questions…" : "Ask a question about this incident…"}
          className="skeuo-well flex-1 px-3 py-2 rounded-md text-xs text-[#eceef2] focus:outline-none focus:border-[#6366f1]"
        />
        <button
          type="submit"
          disabled={busy || disabled || !question.trim()}
          className="skeuo-btn skeuo-btn-primary px-4 py-2 rounded-md text-xs font-semibold shrink-0"
        >
          {busy ? "Thinking…" : "Ask"}
        </button>
      </form>
    </section>
  );
}
