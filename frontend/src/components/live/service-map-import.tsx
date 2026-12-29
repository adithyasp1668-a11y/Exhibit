"use client";

import { useState } from "react";
import { useSearchParams } from "next/navigation";
import { ApiError, request } from "@/lib/live/client";
import { parseServiceManifest } from "@/lib/live/service-map";
import { Problem } from "./bits";
import { useLive, useLoad, useSignIn } from "./provider";

export function ServiceMapImport() {
  const { config, manifest, setManifest, compareTraces, setCompareTraces } = useLive();
  const configured = [...new Set(Object.values(config?.repositories ?? {}))];
  const { reviewer } = useSignIn();
  const params = useSearchParams();
  const installation = params.get("installation_id");
  const [existingInstallation, setExistingInstallation] = useState("");
  const code = params.get("code");
  const state = params.get("state");
  const connection = useLoad(reviewer?.name ?? null, async () => {
    try {
      return await request<{ install_url: string | null; repositories: string[] }>(
        "/api/v2/github/connection",
      );
    } catch (error) {
      if (
        error instanceof ApiError &&
        error.status === 403 &&
        (error.message === "Your account is not in a V2 workspace" ||
          error.message === "Your account is not assigned to an Exhibit workspace")
      ) {
        return null;
      }
      if (error instanceof ApiError && error.status === 404) {
        throw new Error("GitHub connection is unavailable. Ask your Exhibit admin to check the backend URL and workspace configuration.");
      }
      throw error;
    }
  });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  if (!reviewer || connection.data === null) return null;

  async function githubAction(action: "authorize" | "complete" | "scan" | "disconnect") {
    setLoading(true);
    setError("");
    const base = "/api/v2/github";
    try {
      if (action === "authorize") {
        const result = await request<{ url: string }>(base + "/authorize", {
          method: "POST", body: JSON.stringify({ installation_id: installation ?? existingInstallation.trim() }),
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

  return (
    <div className="case-body">
      <div className="button-row">
        {reviewer.roles.includes("operator") && (
          <>
            {connection.data?.install_url && !code && !installation && (
              <>
                <a className="control" href={connection.data.install_url} target="_blank" rel="noopener noreferrer">
                  {connection.data.repositories.length ? "Manage GitHub installation" : "Connect GitHub"} ↗
                </a>
                <details>
                  <summary>Already installed on GitHub?</summary>
                  <form onSubmit={(event) => { event.preventDefault(); void githubAction("authorize"); }}>
                    <p>On GitHub’s installation settings page, copy the number at the end of the address.</p>
                    <label>
                      Installation ID{" "}
                      <input value={existingInstallation} onChange={(event) => setExistingInstallation(event.target.value)}
                        required inputMode="numeric" pattern="[1-9][0-9]{0,18}" />
                    </label>{" "}
                    <button className="control" disabled={loading}>Authorize GitHub access</button>
                  </form>
                </details>
              </>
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
        {manifest && (
          <button className="control" disabled={loading} onClick={() => {
            setManifest(undefined);
            setError("");
          }}>Clear service map</button>
        )}
      </div>
      {loading && <p role="status">Working…</p>}
      {reviewer.roles.includes("operator") && connection.data && !connection.data.install_url && !configured.length && (
        <Problem>Ask your Exhibit admin to configure the GitHub App on the backend to connect a repository.</Problem>
      )}
      {!!configured.length && (
        <p className="quiet-note">GitHub connected: {configured.join(", ")}</p>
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
    </div>
  );
}
