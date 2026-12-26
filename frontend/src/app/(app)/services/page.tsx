"use client";
import { useEffect, useRef, useState } from "react";
import { Expand, Minimize } from "lucide-react";
import { ObservedTrace } from "@/components/graph/observed-trace";
import { Heading, OfflineBadge } from "@/components/workspace/common";
export default function ServicesPage() {
  const map = useRef<HTMLElement>(null);
  const [full, setFull] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    const sync = () => setFull(document.fullscreenElement === map.current);
    document.addEventListener("fullscreenchange", sync);
    return () => document.removeEventListener("fullscreenchange", sync);
  }, []);
  async function toggle() {
    try {
      if (full) await document.exitFullscreen();
      else await map.current?.requestFullscreen();
      setError("");
    } catch {
      setError("Fullscreen is unavailable in this browser.");
    }
  }
  return (
    <>
      <Heading
        title="Service Map"
        description="Inspect observed caller-to-callee dependencies and trace coverage."
      />
      <section className="work-panel map-panel" ref={map}>
        <div className="panel-head">
          <h2>Observed topology</h2>
          <button className="control" onClick={toggle}>
            {full ? <Minimize size={15} /> : <Expand size={15} />}{" "}
            {full ? "Exit fullscreen" : "Fullscreen"}
          </button>
        </div>
        <div className="filter-row">
          <input
            disabled
            aria-label="Search services"
            placeholder="Search services"
          />
          <select disabled aria-label="Service health">
            <option>All health states</option>
          </select>
          <OfflineBadge />
        </div>
        <div className="map-field">
          <ObservedTrace />
        </div>
        <div className="panel-copy">
          <p>
            {error ||
              "Select an observed service to inspect incoming calls, outgoing calls and timing."}
          </p>
        </div>
      </section>
    </>
  );
}
