"use client";

import { useCallback, useEffect, useRef, useState } from "react";

const clamp = (v: number, min = 0, max = 1) => Math.max(min, Math.min(max, v));
const phase = (t: number, start: number, end: number) =>
  clamp((t - start) / (end - start));
const easeOutCubic = (n: number) => 1 - Math.pow(1 - n, 3);
const easeInCubic = (n: number) => n * n * n;
const easeInQuad = (n: number) => n * n;
const easeInOutCubic = (n: number) =>
  n < 0.5 ? 4 * n * n * n : 1 - Math.pow(-2 * n + 2, 3) / 2;
const smooth = (n: number) => n * n * (3 - 2 * n);
const arc = (n: number) => 4 * n * (1 - n);
const easeOutBack = (n: number) => 1 + 2.4 * Math.pow(n - 1, 3) + 1.4 * Math.pow(n - 1, 2);

// Screen eyelids in a 100 x 100 box. The gap between them is the shape of an eye:
// the middle parts first, and the corners follow.
function eyelids(shut: number) {
  const open = 1 - shut;
  const corner = 50 - 62 * easeInCubic(open);
  const middle = 50 - 62 * open;
  const bend = 2 * middle - corner; // puts the middle of the curve at `middle`
  return {
    top: `M-2 -4 H102 V${corner.toFixed(2)} Q50 ${bend.toFixed(2)} -2 ${corner.toFixed(2)} Z`,
    bottom: `M-2 104 H102 V${(100 - corner).toFixed(2)} Q50 ${(100 - bend).toFixed(2)} -2 ${(100 - corner).toFixed(2)} Z`,
  };
}

// Juicy damped rubbery spring for the squishy cartoon letter landings
function squishyBounce(p: number) {
  if (p <= 0) return { sy: 0.2, sx: 1.42, ty: 48, o: 0 };
  if (p >= 1) return { sy: 1, sx: 1, ty: 0, o: 1 };
  const settle = Math.exp(-5.2 * p);
  const osc = Math.cos(p * Math.PI * 3.5);
  const ty = 48 * (1 - easeOutCubic(clamp(p * 2.1)));
  const squash = settle * osc * 0.36;
  return {
    sy: Math.max(0.54, 1 - squash),
    sx: Math.max(0.64, 1 + squash * 0.94),
    ty,
    o: clamp(p * 4.8),
  };
}

// The beats below are written in story seconds. SPEED plays them back faster than written.
// 0.00-1.55  The letters of Exibit bounce in, and an eyeball pops onto each i
// 1.55-2.55  The eyes glance around and blink
// 2.55-3.35  The X logo lands. It knocks the letters into a ring, and the eyes stare at it
// 3.35-5.95  The X spins up a tornado. The letters orbit it and are pulled in one by one
// 5.95-6.45  Dead stop
// 6.40-7.00  It leans in and blinks, and eyelids close over the whole screen
// 7.10-8.10  The eyelids open onto the landing page
const SPEED = 1.3;
const BLINK_SWAP_AT = 7.0;
const TOTAL_END = 8.1;

type CartoonChar = "E" | "x" | "i" | "b" | "t";

function CartoonLetter({ char, uid }: { char: CartoonChar; uid: string }) {
  const gradId = `toy-ink-${uid}`;
  const shineId = `toy-shine-${uid}`;

  return (
    <svg
      viewBox={char === "i" ? "0 0 64 136" : "0 0 112 136"}
      className={`squeezy-char-svg ${char === "i" ? "is-stem" : ""}`}
      aria-hidden="true"
    >
      <defs>
        <linearGradient id={gradId} x1="20%" y1="0%" x2="80%" y2="100%">
          <stop offset="0%" stopColor="#35312d" />
          <stop offset="52%" stopColor="#1c1a18" />
          <stop offset="100%" stopColor="#0f0e0d" />
        </linearGradient>
        <linearGradient id={shineId} x1="0%" y1="0%" x2="0%" y2="100%">
          <stop offset="0%" stopColor="#ffffff" stopOpacity="0.28" />
          <stop offset="100%" stopColor="#ffffff" stopOpacity="0" />
        </linearGradient>
      </defs>

      {char === "E" && (
        <g>
          <path
            d="M28 18 H88 A13 13 0 0 1 88 44 H44 V56 H78 A12 12 0 0 1 78 80 H44 V98 H90 A13 13 0 0 1 90 124 H28 A14 14 0 0 1 14 110 V32 A14 14 0 0 1 28 18 Z"
            fill={`url(#${gradId})`}
          />
          <rect
            x="24"
            y="22"
            width="64"
            height="10"
            rx="5"
            fill={`url(#${shineId})`}
          />
        </g>
      )}

      {char === "x" && (
        <g>
          <path
            d="M20 44 A13 13 0 0 1 38 44 L56 66 L74 44 A13 13 0 0 1 92 62 L72 84 L92 106 A13 13 0 0 1 74 124 L56 102 L38 124 A13 13 0 0 1 20 106 L40 84 L20 62 A13 13 0 0 1 20 44 Z"
            fill={`url(#${gradId})`}
          />
          <ellipse
            cx="36"
            cy="52"
            rx="10"
            ry="4"
            transform="rotate(38 36 52)"
            fill={`url(#${shineId})`}
          />
          <ellipse
            cx="78"
            cy="52"
            rx="9"
            ry="3.6"
            transform="rotate(-38 78 52)"
            fill={`url(#${shineId})`}
          />
        </g>
      )}

      {char === "i" && (
        <g>
          <rect
            x="16"
            y="46"
            width="32"
            height="78"
            rx="16"
            fill={`url(#${gradId})`}
          />
          <rect
            x="22"
            y="51"
            width="10"
            height="34"
            rx="5"
            fill={`url(#${shineId})`}
          />
        </g>
      )}

      {char === "b" && (
        <g>
          <path
            d="M26 14 A14 14 0 0 1 40 28 V48 C48 40 59 38 70 40 C90 44 102 62 100 84 C98 108 82 126 58 126 C49 126 42 123 36 118 A13 13 0 0 1 12 110 V28 A14 14 0 0 1 26 14 Z M60 66 C48 66 40 74 40 84 C40 94 48 102 58 102 C69 102 76 94 76 84 C76 74 70 66 60 66 Z"
            fillRule="evenodd"
            fill={`url(#${gradId})`}
          />
          <rect
            x="20"
            y="20"
            width="11"
            height="36"
            rx="5.5"
            fill={`url(#${shineId})`}
          />
          <ellipse
            cx="72"
            cy="52"
            rx="14"
            ry="5"
            transform="rotate(24 72 52)"
            fill={`url(#${shineId})`}
          />
        </g>
      )}

      {char === "t" && (
        <g>
          <path
            d="M54 18 A14 14 0 0 1 68 32 V44 H82 A12 12 0 0 1 82 68 H68 V92 C68 98 71 101 77 101 C80 101 82 100 85 99 A11.5 11.5 0 0 1 92 120 C86 124 78 126 68 126 C48 126 40 113 40 93 V68 H28 A12 12 0 0 1 28 44 H40 V32 A14 14 0 0 1 54 18 Z"
            fill={`url(#${gradId})`}
          />
          <rect
            x="48"
            y="24"
            width="11"
            height="22"
            rx="5.5"
            fill={`url(#${shineId})`}
          />
        </g>
      )}
    </svg>
  );
}

// Progressive 5-band organic SVG tornado vortex — swirls multiply & thicken as rotation accelerates!
function TornadoSpiralLayer({
  setBandRef,
}: {
  setBandRef: (index: number, el: SVGGElement | null) => void;
}) {
  return (
    <svg
      viewBox="-560 -560 1120 1120"
      className="squeezy-tornado-svg"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="windWarm" x1="0%" y1="0%" x2="100%" y2="0%">
          <stop offset="0%" stopColor="#ff3b00" stopOpacity="0" />
          <stop offset="40%" stopColor="#ff531a" stopOpacity="0.54" />
          <stop offset="76%" stopColor="#ff8a5c" stopOpacity="0.28" />
          <stop offset="100%" stopColor="#ff3b00" stopOpacity="0" />
        </linearGradient>

        <linearGradient id="windDust" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#463f37" stopOpacity="0" />
          <stop offset="48%" stopColor="#463f37" stopOpacity="0.32" />
          <stop offset="100%" stopColor="#463f37" stopOpacity="0" />
        </linearGradient>

        <linearGradient id="windCore" x1="0%" y1="0%" x2="100%" y2="0%">
          <stop offset="0%" stopColor="#ff3b00" stopOpacity="0" />
          <stop offset="50%" stopColor="#ff3b00" stopOpacity="0.68" />
          <stop offset="100%" stopColor="#ffd1bd" stopOpacity="0" />
        </linearGradient>

        <linearGradient id="windThin" x1="0%" y1="0%" x2="100%" y2="0%">
          <stop offset="0%" stopColor="#26221e" stopOpacity="0" />
          <stop offset="50%" stopColor="#26221e" stopOpacity="0.22" />
          <stop offset="100%" stopColor="#26221e" stopOpacity="0" />
        </linearGradient>

        <radialGradient id="funnelMist" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#ff3b00" stopOpacity="0.18" />
          <stop offset="36%" stopColor="#e5d9c6" stopOpacity="0.24" />
          <stop offset="74%" stopColor="#f5efe3" stopOpacity="0.08" />
          <stop offset="100%" stopColor="#f5efe3" stopOpacity="0" />
        </radialGradient>
      </defs>

      <circle cx="0" cy="0" r="520" fill="url(#funnelMist)" />

      {/* Band 1: Inner fast eye-wall (appears FIRST) */}
      <g
        ref={(el) => setBandRef(0, el)}
        opacity="0"
      >
        {[0, 60, 120, 180, 240, 300].map((a) => (
          <g key={`b1-${a}`} transform={`rotate(${a})`}>
            <path
              d="M 32 -142 C 118 -132, 174 -44, 148 56 C 132 114, 86 150, 34 160"
              fill="none"
              stroke="url(#windCore)"
              strokeWidth="6.5"
              strokeLinecap="round"
            />
          </g>
        ))}
      </g>

      {/* Band 2: Tight secondary whips */}
      <g
        ref={(el) => setBandRef(1, el)}
        opacity="0"
      >
        {[18, 63, 108, 153, 198, 243, 288, 333].map((a) => (
          <g key={`b2-${a}`} transform={`rotate(${a})`}>
            <path
              d="M 56 -212 C 170 -190, 232 -66, 196 82 C 172 172, 104 224, 38 234"
              fill="none"
              stroke="url(#windWarm)"
              strokeWidth="5.5"
              strokeLinecap="round"
            />
            <circle cx="176" cy="-112" r="2.6" fill="#ff4a12" opacity="0.58" />
          </g>
        ))}
      </g>

      {/* Band 3: Mid-vortex heavy ribbons + dust streaks */}
      <g
        ref={(el) => setBandRef(2, el)}
        opacity="0"
      >
        {[0, 40, 80, 120, 160, 200, 240, 280, 320].map((a) => (
          <g key={`b3-${a}`} transform={`rotate(${a})`}>
            <path
              d="M 80 -286 C 232 -248, 316 -76, 268 112 C 236 226, 144 294, 48 308"
              fill="none"
              stroke={a % 80 === 0 ? "url(#windDust)" : "url(#windWarm)"}
              strokeWidth={a % 80 === 0 ? "9" : "4.2"}
              strokeLinecap="round"
            />
          </g>
        ))}
      </g>

      {/* Band 4: Wide roaring outer gusts + debris flecks */}
      <g
        ref={(el) => setBandRef(3, el)}
        opacity="0"
      >
        {[12, 48, 84, 120, 156, 192, 228, 264, 300, 336].map((a) => (
          <g key={`b4-${a}`} transform={`rotate(${a})`}>
            <path
              d="M -60 -392 C 155 -396, 344 -276, 404 -74 C 424 -8, 412 68, 382 142"
              fill="none"
              stroke={a % 72 === 12 ? "url(#windWarm)" : "url(#windThin)"}
              strokeWidth={a % 72 === 12 ? "7" : "3"}
              strokeLinecap="round"
            />
            <ellipse
              cx="326"
              cy="-196"
              rx="15"
              ry="2.2"
              fill={a % 72 === 12 ? "#ff3b00" : "#463f37"}
              opacity="0.38"
              transform="rotate(52 326 -196)"
            />
          </g>
        ))}
      </g>

      {/* Band 5: Full-frame outer cyclone edge streaks (roars in at peak spin!) */}
      <g
        ref={(el) => setBandRef(4, el)}
        opacity="0"
      >
        {[0, 36, 72, 108, 144, 180, 216, 252, 288, 324].map((a) => (
          <g key={`b5-${a}`} transform={`rotate(${a})`}>
            <path
              d="M 110 -470 C 340 -430, 505 -180, 468 128 C 438 340, 258 486, 62 508"
              fill="none"
              stroke={a % 72 === 0 ? "url(#windDust)" : "url(#windWarm)"}
              strokeWidth={a % 72 === 0 ? "11" : "4.5"}
              strokeLinecap="round"
            />
            <ellipse
              cx="-342"
              cy="346"
              rx="22"
              ry="2"
              fill="#463f37"
              opacity="0.28"
              transform="rotate(-40 -342 346)"
            />
          </g>
        ))}
      </g>
    </svg>
  );
}

interface RealEyeProps {
  pupilRef: React.RefObject<SVGGElement | null>;
  pupilCoreRef: React.RefObject<SVGCircleElement | null>;
  lidTopRef: React.RefObject<SVGRectElement | null>;
  lidBottomRef: React.RefObject<SVGRectElement | null>;
  eyeId: string;
}

function RealEye({
  pupilRef,
  pupilCoreRef,
  lidTopRef,
  lidBottomRef,
  eyeId,
}: RealEyeProps) {
  const clipId = `eye-clip-${eyeId}`;
  const scleraId = `eye-sclera-${eyeId}`;
  const irisId = `eye-iris-${eyeId}`;
  const veinId = `eye-shadow-${eyeId}`;

  return (
    <svg
      viewBox="0 0 100 100"
      className="squeezy-eye-svg"
      aria-hidden="true"
    >
      <defs>
        <clipPath id={clipId}>
          <circle cx="50" cy="50" r="46" />
        </clipPath>

        <radialGradient id={scleraId} cx="38%" cy="32%" r="68%">
          <stop offset="0%" stopColor="#ffffff" />
          <stop offset="56%" stopColor="#f6f3ed" />
          <stop offset="84%" stopColor="#dcd6cb" />
          <stop offset="100%" stopColor="#b5ada0" />
        </radialGradient>

        <linearGradient id={veinId} x1="50%" y1="0%" x2="50%" y2="48%">
          <stop offset="0%" stopColor="#191919" stopOpacity="0.28" />
          <stop offset="100%" stopColor="#191919" stopOpacity="0" />
        </linearGradient>

        <radialGradient id={irisId} cx="45%" cy="40%" r="55%">
          <stop offset="0%" stopColor="#7c4e26" />
          <stop offset="50%" stopColor="#3c2412" />
          <stop offset="84%" stopColor="#1e120a" />
          <stop offset="100%" stopColor="#0f0a06" />
        </radialGradient>
      </defs>

      <circle cx="50" cy="50" r="47" fill="#191919" />

      <g clipPath={`url(#${clipId})`}>
        <circle cx="50" cy="50" r="46" fill={`url(#${scleraId})`} />
        <circle cx="12" cy="52" r="14" fill="#d98f82" opacity="0.2" />
        <circle cx="90" cy="52" r="14" fill="#d98f82" opacity="0.16" />

        <g ref={pupilRef} transform="translate(0, 0)">
          <circle cx="50" cy="50" r="24" fill="#160f09" />
          <circle cx="50" cy="50" r="22" fill={`url(#${irisId})`} />
          <circle
            cx="50"
            cy="50"
            r="17"
            fill="none"
            stroke="#a56c3a"
            strokeWidth="1.4"
            strokeDasharray="2 3.6"
            opacity="0.48"
          />
          <circle ref={pupilCoreRef} cx="50" cy="50" r="10.5" fill="#070707" />
          <ellipse
            cx="42"
            cy="41"
            rx="5.6"
            ry="3.7"
            transform="rotate(-28 42 41)"
            fill="#ffffff"
            opacity="0.96"
          />
          <circle cx="58" cy="57" r="2.3" fill="#fff6eb" opacity="0.74" />
        </g>

        <rect x="0" y="0" width="100" height="42" fill={`url(#${veinId})`} />

        <rect
          ref={lidTopRef}
          x="0"
          y="0"
          width="100"
          height="0"
          fill="#e7dfd1"
        />
        <rect
          ref={lidBottomRef}
          x="0"
          y="100"
          width="100"
          height="0"
          fill="#ded4c4"
        />
      </g>
    </svg>
  );
}

interface PixarPreloaderProps {
  playKey?: number;
  onDone?: () => void;
}

// `ring` is where on the circle around the X a letter gets knocked to, in degrees clockwise from the right.
const LETTERS: { char: CartoonChar; key: string; delayOrder: number; ring: number }[] = [
  { char: "E", key: "e", delayOrder: 0, ring: 180 }, // outer letters get sucked into the tornado first!
  { char: "x", key: "x", delayOrder: 1.2, ring: 240 },
  { char: "i", key: "i1", delayOrder: 2.2, ring: 300 },
  { char: "b", key: "b", delayOrder: 2.6, ring: 120 },
  { char: "i", key: "i2", delayOrder: 1.7, ring: 60 },
  { char: "t", key: "t", delayOrder: 0.5, ring: 0 },
];

export function PixarPreloader({ playKey = 0, onDone }: PixarPreloaderProps) {
  const [visible, setVisible] = useState(true);
  const [exiting, setExiting] = useState(false);

  const rootRef = useRef<HTMLDivElement>(null);
  const tornadoRef = useRef<HTMLDivElement>(null);
  const slotRefs = useRef<(HTMLSpanElement | null)[]>([]);
  const letterRefs = useRef<(HTMLSpanElement | null)[]>([]);
  const shadowRefs = useRef<(HTMLSpanElement | null)[]>([]);
  const eyeWrapLeftRef = useRef<HTMLSpanElement>(null);
  const eyeWrapRightRef = useRef<HTMLSpanElement>(null);
  const pupilLeftRef = useRef<SVGGElement>(null);
  const pupilRightRef = useRef<SVGGElement>(null);
  const pupilCoreLeftRef = useRef<SVGCircleElement>(null);
  const pupilCoreRightRef = useRef<SVGCircleElement>(null);
  const lidTopLeftRef = useRef<SVGRectElement>(null);
  const lidBottomLeftRef = useRef<SVGRectElement>(null);
  const lidTopRightRef = useRef<SVGRectElement>(null);
  const lidBottomRightRef = useRef<SVGRectElement>(null);

  const emblemRef = useRef<HTMLDivElement>(null);
  const outerXRef = useRef<SVGGElement>(null);
  const centerPupilRef = useRef<SVGGElement>(null);
  const centerLidTopRef = useRef<SVGRectElement>(null);
  const centerLidBottomRef = useRef<SVGRectElement>(null);

  const spiralWrapRef = useRef<HTMLDivElement>(null);
  const bandRefs = useRef<(SVGGElement | null)[]>([]);
  const hudBarRef = useRef<HTMLDivElement>(null);
  const eyeHaloRef = useRef<HTMLDivElement>(null);
  const lidCurtainTopRef = useRef<SVGPathElement>(null);
  const lidCurtainBottomRef = useRef<SVGPathElement>(null);
  const stageBackdropRef = useRef<HTMLDivElement>(null);

  const rafRef = useRef<number>(0);
  const finishTimerRef = useRef<number>(0);
  const doneRef = useRef(false);

  const setBandRef = useCallback((index: number, el: SVGGElement | null) => {
    bandRefs.current[index] = el;
  }, []);

  const triggerExit = useCallback(() => {
    if (doneRef.current) return;
    doneRef.current = true;
    cancelAnimationFrame(rafRef.current);
    setExiting(true);
    window.clearTimeout(finishTimerRef.current);
    finishTimerRef.current = window.setTimeout(() => {
      setVisible(false);
      onDone?.();
    }, 120);
  }, [onDone]);

  useEffect(() => {
    doneRef.current = false;

    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    if (motion.matches) {
      const id = window.setTimeout(() => {
        doneRef.current = true;
        setVisible(false);
        onDone?.();
      }, 0);
      return () => window.clearTimeout(id);
    }

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") triggerExit();
    };
    const onMotionChange = () => {
      if (motion.matches) triggerExit();
    };
    window.addEventListener("keydown", onKeyDown);
    motion.addEventListener("change", onMotionChange);

    const start = performance.now();

    // Where each letter sits in the word, measured from the middle of the screen, and how wide the ring is.
    let rest: { x: number; y: number }[] = [];
    let ringRadius = 0;
    const measure = () => {
      const wrap = tornadoRef.current;
      if (!wrap) return;
      rest = slotRefs.current.map((slot) =>
        slot
          ? {
              x: slot.offsetLeft + slot.offsetWidth / 2 - wrap.offsetWidth / 2,
              y: slot.offsetTop + slot.offsetHeight / 2 - wrap.offsetHeight / 2,
            }
          : { x: 0, y: 0 },
      );
      ringRadius = (emblemRef.current?.offsetWidth ?? 260) * 0.74;
    };
    measure();
    window.addEventListener("resize", measure);

    const draw = (now: number) => {
      if (doneRef.current) return;
      const t = ((now - start) / 1000) * SPEED;

      // Shared by the letters and their eyes: how far the ring has turned.
      const ringTurn = 760 * easeInQuad(phase(t, 3.2, 5.85));

      // 1) Squishy cartoon toy letters bounce in + floor shadows
      // AND during the tornado (3.45–5.95s), each letter peels off individually & orbits inward!
      letterRefs.current.forEach((el, idx) => {
        if (!el) return;
        const p = phase(t, 0.08 + idx * 0.095, 0.88 + idx * 0.095);
        const { sx, sy, ty, o } = squishyBounce(p);
        el.style.opacity = o.toFixed(3);
        el.style.transform = `translate3d(0, ${ty.toFixed(2)}px, 0) scale(${sx.toFixed(3)}, ${sy.toFixed(3)})`;

        const sh = shadowRefs.current[idx];
        if (sh) {
          const lift = clamp(ty / 48);
          const tornadoShadowFade = 1 - phase(t, 3.25, 3.9);
          sh.style.opacity = (o * (1 - 0.55 * lift) * 0.24 * tornadoShadowFade).toFixed(3);
          sh.style.transform = `scaleX(${(sx * (1 - 0.28 * lift)).toFixed(3)})`;
        }

        // The X knocks the letter out to its place on the ring, then the ring turns and shrinks.
        const slot = slotRefs.current[idx];
        const home = rest[idx];
        if (slot && home) {
          const { delayOrder, ring } = LETTERS[idx];
          const knock = phase(t, 2.62, 3.3);
          const out = knock <= 0 ? 0 : easeOutBack(knock);
          const pull = easeInQuad(phase(t, 3.7 + delayOrder * 0.2, 5.3 + delayOrder * 0.2));
          const angle = ((ring + ringTurn) * Math.PI) / 180;
          const radius = ringRadius * (1 - pull);
          const x = (Math.cos(angle) * radius - home.x) * out;
          const y = (Math.sin(angle) * radius - home.y) * out;
          const size = (1 - 0.3 * clamp(out)) * (1 - 0.9 * pull);
          slot.style.transform = `translate3d(${x.toFixed(1)}px, ${y.toFixed(1)}px, 0) rotate(${ringTurn.toFixed(1)}deg) scale(${size.toFixed(3)})`;
          slot.style.opacity = (1 - easeInCubic(phase(pull, 0.6, 1))).toFixed(3);
        }
      });

      // 2) Two real glossy eyeballs pop cleanly above both dotless cartoon "i" stems
      const eyeDropL = phase(t, 0.92, 1.52);
      const eyeDropR = phase(t, 1.06, 1.66);
      const widen =
        phase(t, 2.55, 2.95) * 0.14 +
        0.12 * Math.sin(phase(t, 2.55, 3.0) * Math.PI);
      const surpriseScale = 1 + clamp(widen, 0, 0.18);

      [
        { ref: eyeWrapLeftRef.current, p: eyeDropL },
        { ref: eyeWrapRightRef.current, p: eyeDropR },
      ].forEach(({ ref, p }) => {
        if (!ref) return;
        const b = squishyBounce(p);
        ref.style.opacity = b.o.toFixed(3);
        ref.style.transform = `translate3d(-50%, ${(-b.ty * 0.72).toFixed(2)}px, 0) scale(${(b.sx * surpriseScale).toFixed(3)}, ${(b.sy * surpriseScale).toFixed(3)})`;
      });

      // 3) Expressive eye choreography before getting swept into the tornado
      let gx = 0;
      let gy = 0;
      if (t < 1.68) {
        gx = 0;
      } else if (t < 2.02) {
        gx = 10 * smooth(phase(t, 1.68, 2.02));
        gy = -2 * smooth(phase(t, 1.68, 2.02));
      } else if (t < 2.34) {
        gx = 10 - 20 * smooth(phase(t, 2.02, 2.34));
        gy = -2 * (1 - smooth(phase(t, 2.02, 2.34)));
      } else if (t < 2.66) {
        gx = -10 + 10 * smooth(phase(t, 2.34, 2.66));
      }
      // Once the X lands, both eyes lock on to it and stay locked while they circle it.
      const stare = smooth(phase(t, 2.62, 2.9));
      [
        { pupil: pupilLeftRef.current, core: pupilCoreLeftRef.current, idx: 2 },
        { pupil: pupilRightRef.current, core: pupilCoreRightRef.current, idx: 4 },
      ].forEach(({ pupil, core, idx }) => {
        // From a letter on the ring, the X is straight back along its own angle. The letter turns with the ring.
        const inward = ((LETTERS[idx].ring + 180) * Math.PI) / 180;
        const px = gx * (1 - stare) + Math.cos(inward) * 13 * stare;
        const py = gy * (1 - stare) + Math.sin(inward) * 13 * stare;
        pupil?.setAttribute("transform", `translate(${px.toFixed(2)}, ${py.toFixed(2)})`);
        core?.setAttribute("r", (10.5 + 4 * stare).toFixed(2));
      });

      const blinkL = Math.max(
        arc(phase(t, 1.96, 2.16)),
        arc(phase(t, 2.68, 2.83)),
      );
      const blinkR = Math.max(
        arc(phase(t, 2.0, 2.2)),
        arc(phase(t, 2.72, 2.87)),
      );
      [
        { top: lidTopLeftRef.current, bot: lidBottomLeftRef.current, b: blinkL },
        {
          top: lidTopRightRef.current,
          bot: lidBottomRightRef.current,
          b: blinkR,
        },
      ].forEach(({ top, bot, b }) => {
        const c = b * 0.96;
        top?.setAttribute("height", (c * 58).toFixed(2));
        bot?.setAttribute("height", (c * 48).toFixed(2));
        bot?.setAttribute("y", (100 - c * 48).toFixed(2));
      });

      // 4) Exibit X-Eye Emblem enters -> OUTER X spins -> REAL MULTI-LAYER TORNADO -> DEAD STOP -> SLOW BLINK!
      const emblemIn = phase(t, 2.55, 3.35);
      const tornadoSpin = phase(t, 3.35, 5.95);
      const stopBrake = phase(t, 5.95, 6.22);

      // Outer orange X accelerates through 4 smooth full rotations, locking dead-upright at 1440deg!
      let outerDeg = 0;
      if (t >= 2.55 && t < 3.35) {
        outerDeg = 180 * easeOutCubic(emblemIn);
      } else if (t >= 3.35 && t < 5.95) {
        outerDeg = 180 + 1260 * easeInOutCubic(tornadoSpin);
      } else if (t >= 5.95) {
        outerDeg = 1440;
      }

      if (outerXRef.current) {
        outerXRef.current.setAttribute(
          "transform",
          `rotate(${outerDeg.toFixed(2)} 323 307)`,
        );
      }

      // Emblem stays grounded dead-center with STATIC upright central eye!
      if (emblemRef.current) {
        if (t < 2.55) {
          emblemRef.current.style.opacity = "0";
          emblemRef.current.style.transform =
            "translate3d(-50%, -50%, 0) scale(0.3)";
        } else if (t < 3.35) {
          const p = easeOutBack(emblemIn);
          emblemRef.current.style.opacity = clamp(emblemIn * 6).toFixed(3);
          emblemRef.current.style.transform = `translate3d(-50%, -50%, 0) scale(${(0.3 + 0.72 * p).toFixed(3)})`;
        } else if (t < 5.95) {
          const sc = 1.02 + 0.14 * Math.sin(tornadoSpin * Math.PI);
          emblemRef.current.style.opacity = "1";
          emblemRef.current.style.transform = `translate3d(-50%, -50%, 0) scale(${sc.toFixed(3)})`;
        } else {
          const lockBounce = 1 + 0.035 * Math.sin(stopBrake * Math.PI);
          emblemRef.current.style.opacity = "1";
          const lean = 0.55 * easeInCubic(phase(t, 6.4, BLINK_SWAP_AT));
          emblemRef.current.style.transform = `translate3d(-50%, -50%, 0) scale(${(1.06 * lockBounce + lean).toFixed(3)})`;
        }
      }

      if (tornadoRef.current) {
        tornadoRef.current.style.opacity = t < 5.95 ? "1" : "0";
      }

      // Progressive 5-band tornado swirls: each ring joins IN ORDER as rotation builds up!
      if (spiralWrapRef.current) {
        const show =
          t >= 3.1 && t < 6.04
            ? Math.sin(phase(t, 3.1, 6.04) * Math.PI)
            : 0;
        const scale = 0.8 + 0.4 * Math.sin(tornadoSpin * Math.PI);
        spiralWrapRef.current.style.opacity = clamp(show * 1.15).toFixed(3);
        spiralWrapRef.current.style.transform = `translate3d(-50%, -50%, 0) scale(${scale.toFixed(3)})`;
      }

      const speeds = [1.55, 1.22, 0.92, 0.66, 0.46];
      bandRefs.current.forEach((band, i) => {
        if (!band) return;
        // Stagger each band's appearance so swirls visibly MULTIPLY as it spins faster
        const bandIn = phase(t, 3.15 + i * 0.34, 3.72 + i * 0.34);
        const bandOut = 1 - phase(t, 5.55, 6.0);
        const opacity = easeOutCubic(bandIn) * bandOut * (0.92 - i * 0.06);
        band.setAttribute("opacity", Math.max(0, opacity).toFixed(3));
        band.setAttribute(
          "transform",
          `rotate(${(outerDeg * speeds[i]).toFixed(1)})`,
        );
      });

      // Central Eye pupil locks dead-center
      if (centerPupilRef.current) {
        const focus = t >= 5.95 ? Math.sin(stopBrake * Math.PI) * 2.5 : 0;
        centerPupilRef.current.setAttribute(
          "transform",
          `translate(${focus.toFixed(1)}, 0)`,
        );
      }

      // The blink: eyes shut, a beat of black while the stage is swapped out, then open on the landing page.
      const lidShut =
        t < 7.05 ? easeInOutCubic(phase(t, 6.5, 6.95)) : 1 - easeInOutCubic(phase(t, 7.1, TOTAL_END));

      // Central eye blinks shut right alongside the viewport eyelids
      if (centerLidTopRef.current && centerLidBottomRef.current) {
        const topH = lidShut * 126;
        const botH = lidShut * 116;
        centerLidTopRef.current.setAttribute("height", topH.toFixed(2));
        centerLidBottomRef.current.setAttribute("y", (415 - botH).toFixed(2));
        centerLidBottomRef.current.setAttribute("height", botH.toFixed(2));
      }

      const lids = eyelids(lidShut);
      lidCurtainTopRef.current?.setAttribute("d", lids.top);
      lidCurtainBottomRef.current?.setAttribute("d", lids.bottom);

      // Swap the preloader's cream stage & emblem away invisibly while eyes are shut at t >= BLINK_SWAP_AT
      const swapped = t >= BLINK_SWAP_AT;
      if (stageBackdropRef.current) {
        stageBackdropRef.current.style.opacity = swapped ? "0" : "1";
      }
      if (emblemRef.current && swapped) {
        emblemRef.current.style.opacity = "0";
      }
      if (eyeHaloRef.current && swapped) {
        eyeHaloRef.current.style.opacity = "0";
      }
      if (rootRef.current) {
        rootRef.current.style.setProperty("--bg-alpha", swapped ? "0" : "1");
      }

      if (hudBarRef.current) {
        hudBarRef.current.style.transform = `scaleX(${clamp(t / 6.5).toFixed(3)})`;
        hudBarRef.current.style.opacity = swapped ? "0" : "1";
      }

      // Subtle warm aura behind the static eye during the dead-still hold before blinking
      if (eyeHaloRef.current && !swapped) {
        const holdGlow =
          t >= 5.95 && t <= 6.8
            ? Math.sin(phase(t, 5.95, 6.8) * Math.PI) * 0.55
            : 0;
        eyeHaloRef.current.style.opacity = holdGlow.toFixed(3);
        eyeHaloRef.current.style.transform = `translate3d(-50%, -50%, 0) scale(${(0.85 + holdGlow * 0.45).toFixed(3)})`;
      }

      if (t >= TOTAL_END) {
        triggerExit();
        return;
      }

      rafRef.current = requestAnimationFrame(draw);
    };

    rafRef.current = requestAnimationFrame(draw);

    return () => {
      cancelAnimationFrame(rafRef.current);
      window.clearTimeout(finishTimerRef.current);
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("resize", measure);
      motion.removeEventListener("change", onMotionChange);
    };
  }, [playKey, onDone, triggerExit]);

  if (!visible) return null;

  return (
    <div
      ref={rootRef}
      className="squeezy-preloader"
      data-exiting={exiting}
      role="status"
      aria-live="polite"
      aria-label="Loading Exibit"
    >
      <div ref={stageBackdropRef} className="squeezy-backdrop-layer" aria-hidden="true">
        <div className="squeezy-studio-light" />
        <div className="squeezy-grain" />
      </div>

      <div className="squeezy-rail" aria-hidden="true">
        <div className="squeezy-rail-fill" ref={hudBarRef} />
      </div>

      {/* Subtle warm halo behind the central eye during the dead-still hold */}
      <div className="squeezy-eye-halo" ref={eyeHaloRef} aria-hidden="true" />

      {/* Organic multi-layer SVG tornado wind vortex */}
      <div
        className="squeezy-tornado-spiral"
        ref={spiralWrapRef}
        aria-hidden="true"
      >
        <TornadoSpiralLayer setBandRef={setBandRef} />
      </div>

      {/* Squishy cartoon Exibit wordmark pulled letter-by-letter into the vortex */}
      <div className="squeezy-tornado-wrap" ref={tornadoRef}>
        <div className="squeezy-word" aria-label="Exibit">
          {LETTERS.map(({ char, key }, idx) => {
            const isFirstI = key === "i1";
            const isSecondI = key === "i2";
            const isEyeLetter = isFirstI || isSecondI;

            return (
              <span
                key={key}
                className="squeezy-letter-slot"
                ref={(el) => {
                  slotRefs.current[idx] = el;
                }}
                aria-hidden="true"
              >
                <span
                  className="squeezy-letter"
                  ref={(el) => {
                    letterRefs.current[idx] = el;
                  }}
                >
                  <CartoonLetter char={char} uid={key} />
                </span>

                <span
                  className="squeezy-letter-shadow"
                  ref={(el) => {
                    shadowRefs.current[idx] = el;
                  }}
                />

                {isEyeLetter && (
                  <span
                    className="squeezy-eye-dot"
                    ref={isFirstI ? eyeWrapLeftRef : eyeWrapRightRef}
                  >
                    <RealEye
                      eyeId={isFirstI ? "left" : "right"}
                      pupilRef={isFirstI ? pupilLeftRef : pupilRightRef}
                      pupilCoreRef={
                        isFirstI ? pupilCoreLeftRef : pupilCoreRightRef
                      }
                      lidTopRef={isFirstI ? lidTopLeftRef : lidTopRightRef}
                      lidBottomRef={
                        isFirstI ? lidBottomLeftRef : lidBottomRightRef
                      }
                    />
                  </span>
                )}
              </span>
            );
          })}
        </div>
      </div>

      {/* Exibit Eye Logo — OUTER ORANGE X SPINS, CENTRAL EYE STAYS STATIC & BLINKS */}
      <div className="squeezy-emblem" ref={emblemRef} aria-hidden="true">
        <svg viewBox="30 100 586 414" className="squeezy-emblem-svg">
          <defs>
            <linearGradient id="xOrangeBody" x1="12%" y1="4%" x2="88%" y2="96%">
              <stop offset="0%" stopColor="#ff6e38" />
              <stop offset="42%" stopColor="#ff3b00" />
              <stop offset="100%" stopColor="#c92500" />
            </linearGradient>

            <radialGradient id="centerSclera" cx="44%" cy="38%" r="62%">
              <stop offset="0%" stopColor="#fffaf2" />
              <stop offset="72%" stopColor="#f5efe3" />
              <stop offset="100%" stopColor="#d8ceba" />
            </radialGradient>

            <clipPath id="centerEyeClip">
              <path d="M210 337 C248 264 395 214 460 276 C422 346 294 400 212 345 Q206 343 210 337 Z" />
            </clipPath>
          </defs>

          <g ref={outerXRef} transform="rotate(0 323 307)">
            <path
              d="M120 154 C130 150 210 158 230 160 C270 166 284 224 338 227 C390 228 414 169 450 160 L566 151 Q581 148 574 167 C550 214 487 276 486 311 C485 349 534 386 567 402 Q572 405 566 414 L540 458 Q537 465 527 464 L440 462 C395 461 383 392 318 390 C256 388 240 458 192 461 L77 463 Q65 464 73 448 C104 389 171 346 170 312 C170 278 111 249 81 236 Q77 234 82 225 L114 161 Z"
              fill="url(#xOrangeBody)"
            />
          </g>

          <g clipPath="url(#centerEyeClip)">
            <path
              d="M210 337 C248 264 395 214 460 276 C422 346 294 400 212 345 Q206 343 210 337 Z"
              fill="url(#centerSclera)"
            />
            <g ref={centerPupilRef} transform="translate(0, 0)">
              <circle cx="336" cy="306" r="44" fill="#171615" />
              <circle cx="336" cy="306" r="28" fill="#090908" />
              <ellipse
                cx="320"
                cy="290"
                rx="8.5"
                ry="5.5"
                transform="rotate(-26 320 290)"
                fill="#ffffff"
                opacity="0.96"
              />
              <circle cx="352" cy="322" r="3.4" fill="#ffd9c4" opacity="0.58" />
            </g>

            <rect
              ref={centerLidTopRef}
              x="195"
              y="214"
              width="290"
              height="0"
              fill="#ff3b00"
            />
            <rect
              ref={centerLidBottomRef}
              x="195"
              y="415"
              width="290"
              height="0"
              fill="#d92900"
            />
          </g>
        </svg>
      </div>

      {/* Eyelids over the whole screen. The gap between them is eye-shaped. */}
      <svg className="squeezy-lids" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
        <path ref={lidCurtainTopRef} d="" />
        <path ref={lidCurtainBottomRef} d="" />
      </svg>
    </div>
  );
}
