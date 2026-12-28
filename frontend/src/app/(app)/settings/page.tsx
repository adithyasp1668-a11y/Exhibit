"use client";
import { useEffect, useRef, useState } from "react";
import { AutopilotSettings } from "@/components/live/autopilot";
import { LinkBadge, Problem } from "@/components/live/bits";
import { useAction, useLive, useSignIn } from "@/components/live/provider";
import { Heading, Panel } from "@/components/workspace/common";
import { signOut } from "@/lib/live/client";
export default function SettingsPage() {
  const toggle = useRef<HTMLInputElement>(null);
  const [notice, setNotice] = useState("");
  const { config } = useLive();
  const { reviewer, signIn } = useSignIn();
  const { busy, error, run } = useAction();
  useEffect(() => {
    try {
      if (toggle.current)
        toggle.current.checked =
          localStorage.getItem("exibit-motion") === "reduced";
    } catch {
      /* Use system motion preferences when storage is unavailable. */
    }
  }, []);
  function change(reduced: boolean) {
    document.documentElement.dataset.motion = reduced ? "reduced" : "system";
    try {
      localStorage.setItem(
        "exibit-motion",
        document.documentElement.dataset.motion,
      );
      setNotice("Preference saved on this device.");
    } catch {
      setNotice("Preference applied for this visit.");
    }
  }
  return (
    <>
      <Heading
        title="Settings"
        description="Your account, how this workspace looks, and what it is connected to."
      />
      <Panel title="Appearance">
        <div className="setting-row">
          <div>
            <strong>Reduce motion</strong>
            <p>
              Limit transitions in this workspace. System reduced-motion
              preferences always apply.
            </p>
          </div>
          <input
            type="checkbox"
            aria-label="Reduce motion"
            ref={toggle}
            onChange={(e) => change(e.target.checked)}
          />
        </div>
        <p className="preference-notice" role="status">
          {notice}
        </p>
      </Panel>
      <Panel title="Account">
        <div className="setting-row">
          <div>
            <strong>{reviewer ? reviewer.name : "Not signed in"}</strong>
            <p>
              {reviewer
                ? "Your decisions are saved under this name. You stay signed in for up to 8 hours."
                : "Sign in to see incidents, accept a cause or run a fix."}
            </p>
          </div>
          <button
            className="control"
            disabled={Boolean(busy)}
            onClick={reviewer ? () => void run("sign-out", signOut) : signIn}
          >
            {reviewer ? "Sign out" : "Sign in"}
          </button>
        </div>
        <Problem>{error}</Problem>
      </Panel>
      <AutopilotSettings />
      <Panel title="Connection" action={<LinkBadge />}>
        <div className="case-body">
          <dl className="facts">
            <div>
              <dt>Data</dt>
              <dd>
                {config
                  ? config.data_source === "simulated"
                    ? "Practice shop"
                    : "Live cluster"
                  : "—"}
              </dd>
            </div>
            <div>
              <dt>Default AI model</dt>
              <dd>{config?.models[0] ?? "—"}</dd>
            </div>
            <div>
              <dt>Available providers</dt>
              <dd>
                {config?.offline_demo ? "Local rules" : config
                  ? Object.keys(config.ai_providers ?? {}).map((name) =>
                      name === "openai" ? "OpenAI" : "Gemini").join(", ") || "None configured"
                  : "—"}
              </dd>
            </div>
            <div>
              <dt>Reviewers</dt>
              <dd>
                {config ? (config.reviewers_configured ? "Set up" : "None") : "—"}
              </dd>
            </div>
          </dl>
          <p className="quiet-note">
            These are set on the backend and can’t be changed from here.
          </p>
        </div>
      </Panel>
    </>
  );
}
