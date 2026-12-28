"use client";

import { useRef, useState } from "react";
import { request } from "@/lib/live/client";
import { parseServiceManifest } from "@/lib/live/service-map";
import { Problem } from "./bits";
import { useLive, useSignIn } from "./provider";

export function ServiceMapImport() {
  const { manifest, setManifest, compareTraces, setCompareTraces } = useLive();
  const { reviewer } = useSignIn();
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  if (!reviewer) return null;

  async function scanGitHub() {
    setLoading(true);
    setError("");
    try {
      const result = await request<{ partial: boolean; services: unknown[] }>(
        "/api/v2/github/service-map", { method: "POST" }, 30_000,
      );
      if (!result.services.length) {
        setError("No services were found in the GitHub files scanned.");
        return;
      }
      setManifest({ ...parseServiceManifest(JSON.stringify(result)), github: true, partial: result.partial });
    } catch (error) {
      setError(error instanceof Error ? error.message : "GitHub scan failed.");
    } finally {
      setLoading(false);
    }
  }

  async function read(file: File) {
    setLoading(true);
    setError("");
    try {
      if (file.size > 256 * 1024) throw new Error("Choose a JSON file under 256 KB.");
      setManifest(parseServiceManifest(await file.text()));
    } catch (error) {
      setError(error instanceof Error ? error.message : "Unable to read the map.");
    } finally {
      setLoading(false);
      if (fileInput.current) fileInput.current.value = "";
    }
  }

  return (
    <div className="case-body">
      <div className="button-row">
        {reviewer.roles.includes("operator") && (
          <button className="control" disabled={loading} onClick={scanGitHub}>
            {loading ? "Reading…" : "Scan GitHub repositories"}
          </button>
        )}
        <label className="field">
          Import service map from your project
          <input type="file" ref={fileInput} accept=".json,application/json" disabled={loading}
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) void read(file);
            }} />
        </label>
        {manifest && (
          <button className="control" disabled={loading} onClick={() => {
            setManifest(undefined);
            setError("");
          }}>Remove imported map</button>
        )}
      </div>
      <Problem>{error}</Problem>
      {manifest && (
        <>
          <p role="status">
            {manifest.environment} · {manifest.services.length} {manifest.github ? "discovered" : "declared"} services
          </p>
          {manifest.github && <p className="quiet-note">
            {manifest.partial ? "Partial scan. " : ""}Connections are inferred from repository files. Commit links identify scanned revisions.
          </p>}
          {!manifest.github && <label>
            <input type="checkbox" checked={compareTraces}
              onChange={(event) => setCompareTraces(event.target.checked)} />{" "}
            I confirm the displayed traces are from this environment. Match calls by service ID.
          </label>}
        </>
      )}
      <details className="more">
        <summary>Service map file format</summary>
        <p className="quiet-note">
          Use a JSON file with an environment and a services array. Each service needs a unique
          <code> id</code> matching its trace name. Use <code>calls</code> for IDs of its direct dependencies.
          Optional fields are <code>label</code>, <code>kind</code>, <code>provider</code> and a
          GitHub <code>repository</code> with a full <code>revision</code>. The file stays in this tab.
        </p>
        <pre className="command">{JSON.stringify({
          environment: "staging",
          services: [
            { id: "storefront", label: "Storefront", kind: "Frontend", provider: "Vercel", calls: ["api"] },
            { id: "admin", label: "Admin panel", kind: "Frontend", provider: "Vercel", calls: ["api"] },
            { id: "api", kind: "Backend", provider: "Render", calls: ["razorpay", "firebase", "db", "inventory"] },
            { id: "razorpay", label: "Razorpay", kind: "Payments", provider: "Razorpay" },
            { id: "firebase", label: "Firebase", kind: "Authentication", provider: "Firebase" },
            { id: "db", kind: "Database", provider: "PostgreSQL" },
            { id: "inventory", kind: "Microservice", calls: ["cache"] },
            { id: "cache", kind: "Cache", provider: "Redis" },
          ],
        }, null, 2)}</pre>
      </details>
    </div>
  );
}
