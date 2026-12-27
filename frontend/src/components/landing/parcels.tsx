const TOP = "0,-50 87,0 0,50 -87,0";
const LEFT = "-87,0 0,50 0,146 -87,96";
const RIGHT = "87,0 0,50 0,146 87,96";

function Parcel({ kind }: { kind: "known" | "unknown" | "second" }) {
  return (
    <g className={`parcel parcel-${kind}`}>
      <polygon points={LEFT} />
      <polygon points={RIGHT} />
      <polygon points={TOP} />
      <path d="M-52 -20 L35 30 V74 L52 64 V20 L-35 -30 Z" className="parcel-tape" />
    </g>
  );
}

/** What is known about the shipment. Solid parcels are certain, outlined ones are not.
    The answers beside it decide which parcels show: see .story-decision in landing-depth.css. */
export function Parcels() {
  return (
    <div className="parcels" aria-hidden="true">
      <svg viewBox="-230 -90 460 300">
        <ellipse cx="0" cy="150" rx="205" ry="42" className="parcel-floor" />
        <g className="parcel-first">
          <Parcel kind="unknown" />
          <Parcel kind="known" />
        </g>
        <g className="parcel-again">
          <Parcel kind="second" />
        </g>
      </svg>
      <p>
        <span>Did the first parcel leave?</span>
        <span>Retry now and two may arrive.</span>
        <span>Nothing left. One parcel to send.</span>
      </p>
    </div>
  );
}
