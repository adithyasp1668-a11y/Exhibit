// Static artwork stays server-rendered beneath the interactive trace.
const wires = [
  "M-10 124 128 193 173 193 242 228",
  "M-10 176 93 227 93 251 204 306",
  "M-10 411 94 359 140 359 208 325",
  "M12 470 161 395 193 395 239 372",
  "M650 100 532 159 532 179 403 244",
  "M650 183 541 238 501 238 446 266",
  "M650 358 572 319 525 319 444 278",
  "M650 436 541 381 541 361 455 318",
  "M563 510 437 447 437 421 376 390",
  "M119 516 251 450 251 430 319 396",
];

const nodes = [[128,193],[93,251],[140,359],[161,395],[532,159],[541,238],[525,319],[541,381],[437,447],[251,450]];
const tile = "M-156 -7 -14 -78 Q0 -85 14 -78 L156 -7 Q170 0 156 7 L14 78 Q0 85 -14 78 L-156 7 Q-170 0 -156 -7Z";

function Plate({ y, top = false }) {
  return (
    <g transform={`translate(322 ${y})`}>
      <path d={tile} fill="#0b62ff" filter="url(#bloom)" opacity=".65" />
      <path d="M-163 0v22q0 4 7 8l142 71q14 7 28 0l142-71q7-4 7-8V0L0 80Z"
        fill="url(#edge)" stroke="#428bff" strokeWidth="1.2" />
      <path d="M-162 19 -12 94Q0 100 12 94L162 19" fill="none" stroke="#7cc4ff" opacity=".65" />
      <path d={tile} fill="url(#glass)" fillOpacity={top ? 1 : .84} stroke="url(#rim)" strokeWidth="2" />
      <path d={tile} transform="scale(.93)" fill="url(#engrave)" stroke="#6ca4ff" strokeOpacity=".6" />
      {Array.from({length: 20}, (_, i) => (
        <path key={i} transform={`translate(${-145+i*4} ${17+i*2})`} d="M0 0v8" stroke="#7caaff" opacity=".45" />
      ))}
      {[0,1,2].map(i => <circle key={i} cx={137-i*10} cy={24+i*5} r="2.3" fill="#bceaff" />)}
      {top ? (
        <g transform="matrix(3.25 1.625 -3.25 1.625 0 -52)">
          <path fill="#e9f6ff" d="M8 2H32L26 8H2ZM2 13H20L14 19H2ZM2 24H30L24 30H2Z" />
          <path fill="#7feaff" d="M22 13H28V19H22Z" />
        </g>
      ) : (
        <g fill="none" stroke="#73c8ff">
          <path d={tile} transform="scale(.74)" strokeWidth="2" />
          <path d={tile} transform="scale(.55)" strokeDasharray="6 4" />
        </g>
      )}
    </g>
  );
}

export default function EvidenceStack() {
  return (
    <svg viewBox="0 0 640 550" fill="none" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <linearGradient id="glass" x2=".85" y2="1">
          <stop stopColor="#4b96ff" /><stop offset=".38" stopColor="#1646ab" />
          <stop offset=".73" stopColor="#0a245d" /><stop offset="1" stopColor="#2466ef" />
        </linearGradient>
        <linearGradient id="edge">
          <stop stopColor="#275dd3" /><stop offset=".46" stopColor="#09276f" />
          <stop offset=".5" stopColor="#337aff" /><stop offset=".55" stopColor="#0c379e" />
          <stop offset="1" stopColor="#08173d" />
        </linearGradient>
        <linearGradient id="rim">
          <stop stopColor="#b6eeff" /><stop offset=".3" stopColor="#508cff" />
          <stop offset=".64" stopColor="#bdedff" /><stop offset="1" stopColor="#367eff" />
        </linearGradient>
        <radialGradient id="fade"><stop offset=".46" stopColor="white" /><stop offset="1" stopColor="white" stopOpacity="0" /></radialGradient>
        <pattern id="engrave" width="32" height="16" patternUnits="userSpaceOnUse">
          <path d="M0 0 32 16M32 0 0 16" stroke="#96cbff" strokeWidth=".6" opacity=".45" />
          <circle cx="16" cy="8" r="1" fill="#b8ddff" opacity=".45" />
        </pattern>
        <filter id="bloom" x="-60%" y="-100%" width="220%" height="300%"><feGaussianBlur stdDeviation="17" /></filter>
        <mask id="horizon"><ellipse cx="320" cy="275" rx="320" ry="275" fill="url(#fade)" /></mask>
      </defs>
      <g mask="url(#horizon)">
        <path d="M0 0h640v550H0z" fill="url(#engrave)" opacity=".23" />
        {wires.map((d,i) => (
          <g key={d} stroke={i===6 ? "#ff8998" : "#468cff"} opacity=".55">
            <path d={d} strokeWidth="1.4" />
            <path d={d} transform="translate(0 6)" opacity=".35" />
          </g>
        ))}
        {nodes.map(([x,y],i) => (
          <g key={`${x}-${y}-${i}`} transform={`translate(${x} ${y})`} color={i===6 ? "#ff798c" : "#6caeff"}>
            <circle r="13" fill="currentColor" opacity=".14" />
            <circle r="7" fill="#09172c" stroke="currentColor" />
            <circle r="3" fill="currentColor" />
          </g>
        ))}
      </g>
      <g stroke="#557bbe" strokeDasharray="2 5" opacity=".8">
        <path d="M159 89V390M485 89V390M322 26V482" />
      </g>
      <Plate y={346} />
      <Plate y={264} />
      <Plate y={182} top />
      {[[159,89],[485,89],[322,42],[322,482]].map(([x,y])=>(
        <path key={`${x}-${y}`} transform={`translate(${x} ${y})`} d="M-4 0H4M0-4V4" stroke="#78a9f9" />
      ))}
    </svg>
  );
}
