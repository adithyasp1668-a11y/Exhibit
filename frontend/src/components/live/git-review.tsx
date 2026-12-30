"use client";

import { useRef, useState } from "react";
import { ArrowUpRight } from "lucide-react";
import { commitLink, inspectPatch, MAX_PATCH_BYTES, readGitDraft, type GitDraft } from "@/lib/live/git-review";
import { Problem } from "./bits";

export function GitReview({ service, draftKey, defaultRepository, defaultRevision }: {
  service: string;
  draftKey: string;
  defaultRepository: string;
  defaultRevision?: string;
}) {
  const [draft, setDraft] = useState(() => readGitDraft(draftKey));
  const [saveError, setSaveError] = useState("");
  const repository = draft.repository ?? defaultRepository;
  const revision = draft.revision ?? (repository === defaultRepository ? defaultRevision ?? "" : "");
  const [patch, setPatch] = useState<ReturnType<typeof inspectPatch> | null>(null);
  const [error, setError] = useState("");
  const [reading, setReading] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const selection = useRef(0);
  const link = commitLink(repository, revision);

  function clearPatch() {
    selection.current++;
    setPatch(null);
    setError("");
    setReading(false);
    if (input.current) input.current.value = "";
  }

  function saveDraft(next: GitDraft) {
    clearPatch();
    setDraft(next);
    try {
      window.localStorage.setItem(draftKey, JSON.stringify(next));
      setSaveError("");
    } catch {
      setSaveError("Browser storage is unavailable. These edits will last until you leave this view.");
    }
  }

  async function readPatch(file: File) {
    const current = ++selection.current;
    setPatch(null);
    setError("");
    setReading(true);
    try {
      if (file.size > MAX_PATCH_BYTES) throw new Error("Select a patch of 256 KB or less.");
      const text = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
      const result = inspectPatch(text);
      if (selection.current === current) setPatch(result);
    } catch (reason) {
      if (selection.current === current)
        setError(reason instanceof TypeError ? "Choose a UTF-8 text patch." :
          reason instanceof Error ? reason.message : "Could not read this patch.");
    } finally {
      if (selection.current === current) setReading(false);
    }
  }

  return (
    <div className="case-body git-review">
      <section className="stack">
        <h2>Git review · {service}</h2>
        <p>{defaultRevision ? "Service map supplied the repository and commit. Manual overrides apply only to this review." :
          "Open a specific GitHub commit and inspect a local patch for review."}</p>
        <label className="field">
          GitHub repository
          <input value={repository} placeholder="owner/repository" autoComplete="off"
            maxLength={150} onChange={(event) => {
              saveDraft({ repository: event.target.value });
            }} />
        </label>
        <label className="field">
          Commit SHA
          <input value={revision} placeholder="Full commit hash" autoComplete="off"
            spellCheck={false} maxLength={64} onChange={(event) => {
              saveDraft({ repository: draft.repository ?? (defaultRepository || undefined), revision: event.target.value });
            }} />
        </label>
        <Problem>{saveError}</Problem>
        {link ? (
          <a className="text-link" href={link} target="_blank" rel="noopener noreferrer">
            Open commit on GitHub <ArrowUpRight size={15} />
          </a>
        ) : (repository || revision) && (
          <p className="quiet-note">Enter owner/repository and a full 40- or 64-character commit hash.</p>
        )}
      </section>
      <section className="stack">
        <h2>Local patch (optional)</h2>
        <p className="quiet-note">
          Choose a text file from <code>git diff --no-color</code>. It stays in this tab.
          A local patch cannot authorize deployment.
        </p>
        <label className="field">
          Patch file · up to 256 KB
          <input type="file" ref={input} accept=".patch,.diff,.txt,text/plain"
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) void readPatch(file);
            }} />
        </label>
        {reading && <p role="status">Reading patch…</p>}
        <Problem>{error}</Problem>
        {(patch || reading || error) && (
          <button className="control" onClick={clearPatch}>Clear patch</button>
        )}
        {patch && (
          <>
            <p>{patch.files} {patch.files === 1 ? "file" : "files"} · Local review only</p>
            <pre className="git-patch" aria-label="Local Git diff" tabIndex={0}>
              {patch.lines.map((line, index) => (
                <span key={index} data-line={line.startsWith("+") ? "added" :
                  line.startsWith("-") ? "removed" : line.startsWith("@@") ? "range" : undefined}>
                  {line}{index < patch.lines.length - 1 ? "\n" : ""}
                </span>
              ))}
            </pre>
          </>
        )}
      </section>
    </div>
  );
}
