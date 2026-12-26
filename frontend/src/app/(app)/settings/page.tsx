"use client";
import { useEffect, useRef, useState } from "react";
import { Heading, Panel } from "@/components/workspace/common";
export default function SettingsPage() {
  const toggle = useRef<HTMLInputElement>(null);
  const [notice, setNotice] = useState("");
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
        description="Manage workspace preferences, environment access, and your account."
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
      <div className="details-list">
        {[
          [
            "Environment configuration",
            "An authenticated environment is required to change workspace configuration.",
          ],
          [
            "Notification preferences",
            "Delivery preferences require a connected account.",
          ],
          [
            "Account settings",
            "Identity and permissions are provided by the session service.",
          ],
        ].map(([title, body]) => (
          <details key={title}>
            <summary>{title}</summary>
            <p>{body}</p>
          </details>
        ))}
      </div>
    </>
  );
}
