"use client";

import { useState } from "react";
import { getExhibit } from "@/api";

/** Downloads the full case file: alert, causes, exhibits, history, timeline, decisions, metrics. */
export default function CaseFileButton({ incident, letters }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const download = async () => {
    setBusy(true);
    setError(null);
    try {
      const ids = [...letters.keys()];
      const exhibits = await Promise.all(
        ids.map((id) =>
          getExhibit(id)
            .then((ex) => ({ letter: letters.get(id), ...ex }))
            .catch(() => ({ id, letter: letters.get(id), missing: true }))
        )
      );
      const caseFile = { exported_at: new Date().toISOString(), ...incident, exhibits };
      const blob = new Blob([JSON.stringify(caseFile, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${incident.id}-case-file.json`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <span className="inline-flex flex-col items-end">
      <button
        type="button"
        onClick={download}
        disabled={busy || !incident.causes?.length}
        className="skeuo-btn px-3.5 py-1.5 rounded-md text-xs font-semibold"
        title={!incident.causes?.length ? "Available once there is a diagnosis" : undefined}
      >
        {busy ? "Preparing…" : "Download case file"}
      </button>
      {error && <span className="text-[11px] font-mono text-[#fca5a5] mt-1">{error}</span>}
    </span>
  );
}
