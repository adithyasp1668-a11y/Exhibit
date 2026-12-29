"use client";
import { useRef, useState } from "react";
import { v2Api } from "@/lib/v2/client";
import type { IntakePermission } from "@/lib/v2/types";
import { ConnectionGuide } from "./connection-guide";
import { Panel } from "@/components/workspace/common";
import {
  keyState,
  LIFETIMES,
  nameProblem,
  replacementScope,
  type ApiKey,
  type CreatedKey,
} from "@/lib/live/api-keys";
import { when } from "@/lib/live/cases";
import { ApiError, request } from "@/lib/live/client";
import { Problem, SignInFirst, Tag } from "./bits";
import { useAction, useLoad, useSignIn } from "./provider";
import "./api-keys.css";

const PATH = "/api/v2/keys";

/** The key is only held here, so it is gone when this closes or the page reloads. */
function NewKey({ made, close }: { made: CreatedKey; close: () => void }) {
  const [copied, setCopied] = useState("");
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(made.key);
      setCopied("Copied.");
    } catch {
      setCopied("Couldn’t copy. Select the key and copy it yourself.");
    }
  };
  return (
    <section className="key-new" aria-labelledby="key-new-title">
      <h3 id="key-new-title">Key for {made.source}</h3>
      <p>
        Copy it now. You can’t see it again after you close this. Keep it in a
        secret store, never in Git.
      </p>
      <code tabIndex={0}>{made.key}</code>
      <div className="button-row">
        <button className="control strong" autoFocus onClick={() => void copy()}>
          Copy key
        </button>
        <button className="control" onClick={close}>
          I’ve saved it
        </button>
        <span role="status">{copied}</span>
      </div>
      <p className="quiet-note">
        Set <code>EXHIBIT_API_KEY</code> in your backend environment. Use it as
        the Bearer token when sending events or service snapshots. The Prometheus
        connector uses <code>EXHIBIT_V2_TOKEN</code>.
      </p>
    </section>
  );
}

/** Creates, lists and revokes the keys that connected systems use to send data. */
export function ApiKeysPanel() {
  const { reviewer } = useSignIn();
  // Another person must never see a key that the last one created.
  return <Keys key={reviewer?.name ?? ""} />;
}

function Keys() {
  const { reviewer } = useSignIn();
  const { busy, error, run, setError } = useAction();
  const { data, error: failed, reload } = useLoad(
    reviewer ? `api-keys:${reviewer.name}` : null,
    async () => {
      try {
        return await request<{ workspace: string; keys: ApiKey[] }>(PATH);
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) {
          throw new Error(
            "The API key endpoint is unavailable. Ask your Exhibit admin to check the backend URL and workspace configuration.",
          );
        }
        throw error;
      }
    },
  );
  const v2 = process.env.NEXT_PUBLIC_EXHIBIT_V2 === "1";
  const connection = useLoad(data && v2 ? data.workspace : null, async () => {
    try { return await v2Api.connection(); }
    catch (error) {
      if (error instanceof ApiError && error.status === 404) return null;
      throw error;
    }
  });
  const shownConnection = connection.data === undefined ? connection.last : connection.data;
  const [environment, setEnvironment] = useState("default");
  const [permissions, setPermissions] = useState<IntakePermission[]>(["events", "service_snapshots"]);
  const [made, setMade] = useState<CreatedKey>();
  const [source, setSource] = useState("");
  const [days, setDays] = useState("90");
  const [asking, setAsking] = useState<ApiKey>();
  const name = useRef<HTMLInputElement>(null);
  const operator = reviewer?.roles.includes("operator");

  const create = async () => {
    const problem = nameProblem(source);
    if (problem) {
      setError(problem);
      name.current?.focus();
      return;
    }
    if ((v2 && connection.data === undefined) || (connection.data && !permissions.length)) return;
    const done = await run("create", async () =>
      setMade(
        await request<CreatedKey>(PATH, {
          method: "POST",
          body: JSON.stringify({
            source,
            ...(connection.data ? { environment, permissions } : {}),
            expires_in_days: days ? Number(days) : null,
          }),
        }),
      ),
    );
    if (done) setSource("");
    connection.reload();
    reload(); // after a lost answer too, because the key may exist
  };
  const revoke = async (key: ApiKey) => {
    await run(key.id, () =>
      request(`${PATH}/${key.id}/revoke`, { method: "POST" }),
    );
    setAsking(undefined);
    connection.reload();
    if (made?.id === key.id) setMade(undefined);
    reload();
  };
  const replace = (key: ApiKey) => {
    const scope = replacementScope(key);
    setEnvironment(scope.environment);
    setPermissions(scope.permissions);
    setSource(key.source);
    name.current?.focus();
  };

  return (
    <Panel title="API keys">
      <div className="case-body api-keys">
        <p>
          A key lets one of your systems send data to Exhibit. It can’t read
          incidents or run a fix.
        </p>
        {!reviewer && <SignInFirst>Sign in to manage API keys.</SignInFirst>}
        <Problem>{failed ?? error ?? connection.error}</Problem>
        {reviewer && !data && !failed && (
          <p className="quiet-note" role="status">
            Loading…
          </p>
        )}
        {data && process.env.NEXT_PUBLIC_EXHIBIT_V2 === "1" && <ConnectionGuide key={data.workspace} workspace={data.workspace} keys={data.keys} connection={shownConnection} refreshConnection={connection.reload} requestedEnv={environment} setRequestedEnv={setEnvironment} />}
        {made && <NewKey key={made.id} made={made} close={() => setMade(undefined)} />}
        {data && operator && !made && (
          <form
            className="key-form"
            noValidate
            onSubmit={(event) => {
              event.preventDefault();
              void create();
            }}
          >
            <label className="field">
              <span>System name</span>
              <input
                ref={name}
                value={source}
                placeholder="production"
                autoComplete="off"
                autoCapitalize="none"
                spellCheck={false}
                maxLength={64}
                onChange={(event) => setSource(event.target.value)}
              />
            </label>
            <label className="field">
              <span>Expires after</span>
              <select value={days} onChange={(event) => setDays(event.target.value)}>
                {LIFETIMES.map(({ value, label }) => (
                  <option key={label} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            {connection.data && <fieldset className="stack">
              <legend>Credential permissions</legend>
              <p>Environment: {environment}</p>
              {(["events", "service_snapshots"] as const).map((permission) => <label key={permission}>
                <input type="checkbox" checked={permissions.includes(permission)} onChange={(event) =>
                  setPermissions(event.target.checked ? [...permissions, permission] : permissions.filter((p) => p !== permission))} />
                {permission === "events" ? "Business events" : "Service metrics"}
              </label>)}
            </fieldset>}
            <button className="control strong" disabled={Boolean(busy) || (v2 && connection.data === undefined) || Boolean(connection.data && !permissions.length)}>
              {busy === "create" ? "Creating…" : "Create key"}
            </button>
          </form>
        )}
        {data && !operator && (
          <p className="quiet-note">
            Only an operator can create or revoke keys.
          </p>
        )}
        {data?.keys.length === 0 && (
          <p className="quiet-note">No keys in {data.workspace} yet.</p>
        )}
        {asking && (
          <section className="key-new" aria-labelledby="key-revoke-title">
            <h3 id="key-revoke-title">
              Revoke {asking.hint}… for {asking.source}?
            </h3>
            <p>
              {asking.source} can’t send data with this key any more, starting
              now. This can’t be undone.
            </p>
            <div className="button-row">
              <button
                key={asking.id}
                className="control"
                autoFocus
                onClick={() => setAsking(undefined)}
              >
                Keep it
              </button>
              <button
                className="control strong"
                disabled={Boolean(busy)}
                onClick={() => void revoke(asking)}
              >
                {busy === asking.id ? "Revoking…" : "Revoke key"}
              </button>
            </div>
          </section>
        )}
        {data && data.keys.length > 0 && (
          <div className="table-scroll">
            <table>
              <caption className="sr-only">API keys in {data.workspace}</caption>
              <thead>
                <tr>
                  <th>System</th>
                  <th>Status</th>
                  <th>Last used (UTC)</th>
                  <th>Expires (UTC)</th>
                  <th>Created (UTC)</th>
                  {operator && <th>Actions</th>}
                </tr>
              </thead>
              <tbody>
                {data.keys.map((key) => {
                  const { tone, label } = keyState(key);
                  return (
                    <tr key={key.id}>
                      <td>
                        <strong>{key.source}</strong>
                        <small>
                          <code>{key.hint}…</code>
                        </small>
                      </td>
                      <td>
                        <Tag tone={tone}>{label}</Tag>
                        {key.revoked_at && (
                          <small>
                            {when(key.revoked_at)} by {key.revoked_by}
                          </small>
                        )}
                      </td>
                      <td>{key.last_used_at ? when(key.last_used_at) : "Never"}</td>
                      <td>{key.expires_at ? when(key.expires_at) : "Never"}</td>
                      <td>
                        {when(key.created_at)}
                        <small>by {key.created_by}</small>
                      </td>
                      {operator && (
                        <td>
                          {key.status === "active" && (
                            <div className="button-row">
                              {!made && (
                                <button
                                  className="control"
                                  aria-label={`Replace the ${key.source} key ${key.hint}`}
                                  onClick={() => replace(key)}
                                >
                                  Replace
                                </button>
                              )}
                              <button
                                className="control"
                                aria-label={`Revoke the ${key.source} key ${key.hint}`}
                                onClick={() => setAsking(key)}
                              >
                                Revoke
                              </button>
                            </div>
                          )}
                        </td>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        {data && operator && data.keys.length > 0 && (
          <p className="quiet-note">
            To replace a key without losing data, create a new one with the same
            system name, switch the system to it, then revoke the old one.
          </p>
        )}
      </div>
    </Panel>
  );
}
