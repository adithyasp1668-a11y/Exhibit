"use client";
import { useState } from "react";
import { evidenceIds } from "@/lib/live/cases";
import { api } from "@/lib/live/client";
import type { Case } from "@/lib/live/types";
import { Problem } from "./bits";
import { EvidenceChips } from "./evidence";
import { ProviderChoice } from "./provider-choice";
import { useAction } from "./provider";

const STARTERS = [
  "Why is this the cause?",
  "What evidence supports it?",
  "What should we check next?",
];

/** Questions about one case, answered only from the evidence it collected. */
export function AskBox({
  item,
  onOpen,
}: {
  item: Case;
  onOpen: (id: string) => void;
}) {
  const { busy, error, run } = useAction();
  const [provider, setProvider] = useState("");
  const [question, setQuestion] = useState("");
  const [answers, setAnswers] = useState<
    { question: string; answer: string; cited: string[] }[]
  >([]);
  const known = evidenceIds(item);
  if (!item.causes.length || !known.length)
    return (
      <p className="quiet-note">
        You can ask questions once the investigation has found something.
      </p>
    );
  const ask = (text: string) => {
    const asked = text.trim();
    if (asked.length < 2 || busy) return;
    void run("ask", async () => {
      const reply = await api.ask(item.id, asked, provider);
      setAnswers((list) => [
        {
          question: asked,
          answer: reply.answer,
          cited: reply.cited_exhibits.filter((id) => known.includes(id)),
        },
        ...list,
      ]);
      setQuestion("");
    });
  };
  return (
    <div className="stack">
      <ProviderChoice onChange={setProvider} disabled={Boolean(busy)} />
      <form
        className="ask"
        onSubmit={(event) => {
          event.preventDefault();
          ask(question);
        }}
      >
        <input
          aria-label="Ask about this incident"
          placeholder="Ask about this incident"
          maxLength={1000}
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
        />
        <button
          className="control strong"
          disabled={Boolean(busy) || question.trim().length < 2}
        >
          {busy ? "Thinking…" : "Ask"}
        </button>
      </form>
      <div className="button-row">
        {STARTERS.map((text) => (
          <button
            key={text}
            className="control"
            disabled={Boolean(busy)}
            onClick={() => ask(text)}
          >
            {text}
          </button>
        ))}
      </div>
      <Problem>{error}</Problem>
      {answers.map((entry, index) => (
        <article className="answer" key={answers.length - index}>
          <strong>{entry.question}</strong>
          <p>
            {entry.answer || "The evidence in this case doesn’t answer that."}
          </p>
          {entry.cited.length || !entry.answer ? (
            <EvidenceChips ids={entry.cited} onOpen={onOpen} />
          ) : (
            <p className="quiet-note">
              This answer points to no evidence, so treat it as a guess.
            </p>
          )}
        </article>
      ))}
    </div>
  );
}
