"use client";

import { useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { ApiError, request } from "@/lib/live/client";
import { parseServiceManifest } from "@/lib/live/service-map";
import { Problem } from "./bits";
import { useLive, useLoad, useSignIn } from "./provider";

export function ServiceMapImport() {
  const { manifest, setManifest, compareTraces, setCompareTraces } = useLive();
  const { reviewer } = useSignIn();
  const params = useSearchParams();
  const installation = params.get("installation_id");
  const code = params.get("code");
  const state = params.get("state");
  const connection = useLoad(reviewer?.name ?? null, async () => {
    try {
      return await request<{ install_url: string | null; repositories: string[] }>(
        "/api/v2/github/connection",
      );
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) {
        throw new Error("GitHub connection is unavailable. Ask your Exhibit admin to check the dashboard’s backend URL and enable V2 on the backend.");
      }
      throw error;
    }
  });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  if (!reviewer) return null;

  async function githubAction(action: "authorize" | "complete" | "scan" | "disconnect") {
    setLoading(true);
    setError("");
    const base = "/api/v2/github";
    try {
      if (action === "authorize") {
        const result = await request<{ url: string }>(base + "/authorize", {
          method: "POST", body: JSON.stringify({ installation_id: installation }),
        });
        const url = new URL(result.url);
        if (url.origin !== "https://github.com" || url.pathname !== "/login/oauth/authorize")
          throw new Error("Invalid GitHub authorization URL.");
        window.location.assign(url);
        return;
      }
      if (action === "disconnect") {
        await request(base + "/connection", { method: "DELETE" });
        if (manifest?.github) setManifest(undefined);
        connection.reload();
        return;
      }
      if (action === "complete") {
        await request(base + "/complete", {
          method: "POST", body: JSON.stringify({ code, state }),
        });
        window.history.replaceState(null, "", "/services");
        connection.reload();
      }
      if (manifest?.github) setManifest(undefined);
      const result = await request<{ partial: boolean; services: unknown[] }>(
        base + "/service-map", { method: "POST" }, 35_000,
      );
      if (!result.services.length) {
        setError("No services were found in the GitHub files scanned.");
        return;
      }
      setManifest({ ...parseServiceManifest(JSON.stringify(result)), github: true, partial: result.partial });
    } catch (error) {
      setError(error instanceof Error ? error.message : "GitHub request failed.");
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
          <>
            {connection.data?.install_url && !code && !installation && (
              <a className="control" href={connection.data.install_url}>
                {connection.data.repositories.length ? "Update GitHub connection" : "Connect GitHub"}
              </a>
            )}
            {installation && !code && (
              <button className="control" disabled={loading} onClick={() => githubAction("authorize")}>
                Authorize GitHub access
              </button>
            )}
            {code && state && (
              <button className="control strong" disabled={loading} onClick={() => githubAction("complete")}>
                Finish connecting and build map
              </button>
            )}
            {(installation || code || params.has("error")) && (
              <button className="control" disabled={loading} onClick={() => {
                window.history.replaceState(null, "", "/services");
                setError("");
              }}>Clear GitHub callback</button>
            )}
            <button className="control" disabled={loading} onClick={() => githubAction("scan")}>
              Scan GitHub repositories
            </button>
            {!!connection.data?.repositories.length && (
              <button className="control" disabled={loading} onClick={() => githubAction("disconnect")}>
                Disconnect GitHub
              </button>
            )}
          </>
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
      {loading && <p role="status">Working…</p>}
      {reviewer.roles.includes("operator") && connection.data && !connection.data.install_url && (
        <Problem>Ask your Exhibit admin to configure the GitHub App on the backend to connect a repository.</Problem>
      )}
      {!!connection.data?.repositories.length && (
        <p className="quiet-note">Connected repositories: {connection.data.repositories.join(", ")}</p>
      )}
      {params.has("error") && <Problem>GitHub authorization was cancelled. Connect again to retry.</Problem>}
      <Problem>{error || connection.error}</Problem>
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
