"use client";

/** A clickable citation: "Exhibit A · MET-3" as a physical tag. */
export default function ExhibitTag({ id, letter, active = false, onSelect, size = "sm" }) {
  const label = letter ? `Exhibit ${letter} ${id}` : id;
  return (
    <button
      type="button"
      onClick={() => onSelect?.(id)}
      aria-pressed={active}
      aria-label={`Open ${label}`}
      title={`Open ${label}`}
      className={`ex-btn rounded font-mono font-semibold ${
        size === "xs" ? "pl-0.5 pr-1.5 py-0.5 text-label" : "pl-1 pr-2 py-0.5 text-caption"
      } ${active ? "ex-btn-primary" : ""}`}
    >
      {letter && (
        <span
          className={`px-1 rounded-sm border leading-tight ${
            active ? "bg-[#1d3f86] border-[#7aa3f0] text-warning" : "bg-well border-[#3a404d] text-warning"
          }`}
        >
          {letter}
        </span>
      )}
      {letter && " "}{id}
    </button>
  );
}
