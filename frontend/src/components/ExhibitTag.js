"use client";

/** A clickable citation: "Exhibit A · MET-3" as a physical tag. */
export default function ExhibitTag({ id, letter, active = false, onSelect, size = "sm" }) {
  const label = letter ? `Exhibit ${letter}, ${id}` : id;
  return (
    <button
      type="button"
      onClick={() => onSelect?.(id)}
      aria-pressed={active}
      aria-label={`Open ${label}`}
      title={`Open ${label}`}
      className={`skeuo-btn rounded font-mono font-semibold ${
        size === "xs" ? "pl-0.5 pr-1.5 py-0.5 text-[10px]" : "pl-1 pr-2 py-0.5 text-[11px]"
      } ${active ? "skeuo-btn-primary" : ""}`}
    >
      {letter && (
        <span
          className={`px-1 rounded-sm border leading-tight ${
            active ? "bg-[#1d3f86] border-[#7aa3f0] text-[#fde68a]" : "bg-[#15181c] border-[#3a404d] text-[#fbbf24]"
          }`}
        >
          {letter}
        </span>
      )}
      {id}
    </button>
  );
}
