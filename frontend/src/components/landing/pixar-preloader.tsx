"use client";

import Image from "next/image";
import { useCallback, useEffect, useRef, useState } from "react";
import { SkipForward } from "lucide-react";

const clamp = (v: number, min = 0, max = 1) => Math.max(min, Math.min(max, v));
const phase = (t: number, start: number, end: number) =>
  clamp((t - start) / (end - start));
const smooth = (n: number) => n * n * (3 - 2 * n);
const easeOutCubic = (n: number) => 1 - Math.pow(1 - n, 3);
const easeInOutQuad = (n: number) =>
  n < 0.5 ? 2 * n * n : 1 - Math.pow(-2 * n + 2, 2) / 2;
const arc = (n: number) => 4 * n * (1 - n);

const DURATION = 4.25;

interface PixarPreloaderProps {
  playKey?: number;
  onDone?: () => void;
}

export function PixarPreloader({ playKey = 0, onDone }: PixarPreloaderProps) {
  const [visible, setVisible] = useState(true);
  const [exiting, setExiting] = useState(false);

  const stageRef = useRef<HTMLDivElement>(null);
  const lockupBoxRef = useRef<HTMLDivElement>(null);
  const actorRef = useRef<HTMLDivElement>(null);
  const shadowRef = useRef<HTMLDivElement>(null);
  const spotRef = useRef<HTMLDivElement>(null);
  const wordRef = useRef<HTMLDivElement>(null);
  const pupilRef = useRef<SVGGElement>(null);
  const lidTopRef = useRef<SVGRectElement>(null);
  const lidBottomRef = useRef<SVGRectElement>(null);
  const dustLeftRef = useRef<HTMLDivElement>(null);
  const dustRightRef = useRef<HTMLDivElement>(null);
  const dustLandLeftRef = useRef<HTMLDivElement>(null);
  const dustLandRightRef = useRef<HTMLDivElement>(null);
  const glintRef = useRef<SVGCircleElement>(null);
  const progressRef = useRef<HTMLDivElement>(null);

  const rafRef = useRef<number>(0);
  const finishTimerRef = useRef<number>(0);
  const doneRef = useRef(false);

  const triggerExit = useCallback(() => {
    if (doneRef.current) return;
    doneRef.current = true;
    cancelAnimationFrame(rafRef.current);
    setExiting(true);
    window.clearTimeout(finishTimerRef.current);
    finishTimerRef.current = window.setTimeout(() => {
      setVisible(false);
      onDone?.();
    }, 520);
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

    const draw = (now: number) => {
      if (doneRef.current) return;
      const t = (now - start) / 1000;

      // Measure responsive stage width so every hop scales cleanly from phone to ultrawide
      const boxW = lockupBoxRef.current?.clientWidth || 720;
      const boxH = lockupBoxRef.current?.clientHeight || 160;
      const jumpScale = clamp(boxW / 720, 0.55, 1.15);

      // In lockup.png (1465×320), the orange X-eye spans 0%..35.3% of the width (center ~17.65%)
      const homeX = 0; // actor container is anchored directly over the X-eye home slot!
      const startX = -boxW * 0.72;
      const p1X = -boxW * 0.44;
      const p2X = -boxW * 0.21;
      const p3X = boxW * 0.08; // hops slightly past home to inspect "Exibit" up close!

      // Progress bar
      if (progressRef.current) {
        const pct = clamp(t / (DURATION - 0.55));
        progressRef.current.style.transform = `scaleX(${easeOutCubic(pct)})`;
      }

      // ---- Choreography phases (seconds) ----
      const h1 = phase(t, 0.18, 0.64); // Big energetic entrance hop
      const h2 = phase(t, 0.64, 1.04); // Medium bouncy hop
      const h3 = phase(t, 1.04, 1.38); // Short eager hop to inspect "Exibit"
      const lookL = phase(t, 1.42, 1.66); // Look back at empty home spot
      const lookR = phase(t, 1.66, 1.92); // Look right across "Exibit"
      const lookCenter = phase(t, 1.92, 2.1); // Settle gaze
      const crouch = phase(t, 2.1, 2.38); // Deep Pixar anticipation crouch!
      const leap = phase(t, 2.38, 2.88); // Dramatic high arc back into home slot
      const settle = phase(t, 2.88, 3.4); // Heavy stomp + damped jelly wobble
      const stare = phase(t, 3.16, 3.72); // Iconic camera stare

      let x = startX;
      let y = 0;
      let scaleX = 1;
      let scaleY = 1;
      let rot = 0;
      let skewX = 0;

      if (t < 0.18) {
        x = startX;
      } else if (t < 0.64) {
        x = startX + (p1X - startX) * h1;
        y = 148 * jumpScale * arc(h1);
        const takeOff = Math.exp(-Math.pow((h1 - 0.08) / 0.12, 2));
        const land = Math.exp(-Math.pow((h1 - 0.94) / 0.1, 2));
        scaleX = 1 - 0.16 * takeOff + 0.22 * land;
        scaleY = 1 + 0.18 * takeOff - 0.2 * land;
        rot = 15 * (1 - 2 * h1) * Math.max(0.2, arc(h1));
        skewX = -7 * (1 - 2 * h1) * arc(h1);
      } else if (t < 1.04) {
        x = p1X + (p2X - p1X) * easeInOutQuad(h2);
        y = 104 * jumpScale * arc(h2);
        const sq =
          Math.exp(-Math.pow(h2 / 0.14, 2)) +
          Math.exp(-Math.pow((1 - h2) / 0.14, 2));
        const st = arc(h2);
        scaleX = 1 + 0.18 * sq - 0.12 * st;
        scaleY = 1 - 0.16 * sq + 0.15 * st;
        rot = 12 * (1 - 2 * h2);
        skewX = -4.5 * (1 - 2 * h2) * st;
      } else if (t < 1.38) {
        x = p2X + (p3X - p2X) * easeOutCubic(h3);
        y = 64 * jumpScale * arc(h3);
        const landWobble = Math.sin(phase(t, 1.24, 1.38) * Math.PI);
        scaleX = 1 + 0.15 * landWobble - 0.08 * arc(h3);
        scaleY = 1 - 0.13 * landWobble + 0.1 * arc(h3);
        rot = 9 * (1 - 2 * h3) - 4 * landWobble;
      } else if (t < 2.1) {
        // Curious lean-in looking left & right
        x = p3X + 8 * Math.sin(lookR * Math.PI) - 6 * Math.sin(lookL * Math.PI);
        const bob = Math.sin(phase(t, 1.38, 1.66) * Math.PI) * 0.035;
        scaleX = 1 + bob;
        scaleY = 1 - bob;
        rot = -9 * Math.sin(lookL * Math.PI) + 11 * Math.sin(lookR * Math.PI);
        skewX =
          2.5 * Math.sin(lookR * Math.PI) - 2.5 * Math.sin(lookL * Math.PI);
      } else if (t < 2.38) {
        // Deep Pixar anticipation crouch before the stomp
        const c = easeOutCubic(crouch);
        x = p3X + 10 * c;
        y = -6 * jumpScale * c;
        scaleX = 1 + 0.27 * c;
        scaleY = 1 - 0.27 * c;
        rot = 10 * c;
      } else if (t < 2.88) {
        // High dramatic arc into the exact home slot!
        const l = easeInOutQuad(leap);
        x = p3X + 10 + (homeX - (p3X + 10)) * l;
        y = Math.max(150, boxH * 1.15) * arc(leap);
        const st = arc(leap);
        scaleX = 1 - 0.18 * st;
        scaleY = 1 + 0.21 * st;
        rot = -20 * Math.sin(leap * Math.PI);
        skewX = 8 * Math.sin(leap * Math.PI);
      } else {
        // Stomp + juicy damped jelly settle
        x = homeX;
        const damp = Math.exp(-5.4 * settle);
        const wave = Math.cos(settle * Math.PI * 3.8);
        const squash = damp * Math.max(-0.18, wave) * (t < 3.4 ? 1 : 0);
        scaleX = 1 + 0.28 * squash;
        scaleY = 1 - 0.26 * squash;
        rot = -5 * damp * Math.sin(settle * Math.PI * 2.5);
      }

      // Crisp screen micro-shake on stomp impact (t = 2.88..3.16)
      if (stageRef.current) {
        const shakeP = phase(t, 2.88, 3.16);
        const shakeAmp = t >= 2.88 && t < 3.16 ? 6 * Math.exp(-7 * shakeP) : 0;
        const sy = shakeAmp * Math.sin(shakeP * Math.PI * 6);
        const sx = shakeAmp * 0.4 * Math.cos(shakeP * Math.PI * 5);
        stageRef.current.style.transform = `translate3d(${sx.toFixed(2)}px, ${sy.toFixed(2)}px, 0)`;
      }

      // Apply hero actor transform
      if (actorRef.current) {
        actorRef.current.style.transform = `translate3d(${x.toFixed(2)}px, ${(-y).toFixed(2)}px, 0) scale(${scaleX.toFixed(3)}, ${scaleY.toFixed(3)}) rotate(${rot.toFixed(2)}deg) skewX(${skewX.toFixed(2)}deg)`;
        actorRef.current.style.opacity = t < 0.16 ? "0" : "1";
      }

      // Ground contact shadow
      if (shadowRef.current) {
        const hRatio = clamp(y / (210 * jumpScale));
        const sScale = 1 - 0.42 * hRatio;
        const sOpacity = t < 0.18 ? 0 : (1 - 0.58 * hRatio) * 0.34;
        shadowRef.current.style.transform = `translate3d(${x.toFixed(2)}px, 0, 0) scaleX(${(sScale * scaleX).toFixed(3)}) scaleY(${sScale.toFixed(3)})`;
        shadowRef.current.style.opacity = sOpacity.toFixed(3);
      }

      // Studio radial spotlight tracks the bouncing actor
      if (spotRef.current) {
        spotRef.current.style.transform = `translate3d(${(x * 0.65).toFixed(2)}px, 0, 0)`;
      }

      // "Exibit" wordmark reacts with a playful shockwave hop on stomp!
      if (wordRef.current) {
        const impactWave = phase(t, 2.88, 3.44);
        const shock = t >= 2.88 ? Math.exp(-5.6 * impactWave) : 0;
        const bounceUp =
          t >= 2.88 ? Math.abs(Math.sin(impactWave * Math.PI * 2.1)) * shock : 0;
        const wY = -20 * jumpScale * bounceUp;
        const wRot = 2.6 * Math.sin(impactWave * Math.PI * 1.5) * shock;
        const wScaleY = 1 - 0.05 * shock * Math.cos(impactWave * Math.PI * 3);
        wordRef.current.style.transform = `translate3d(0, ${wY.toFixed(2)}px, 0) rotate(${wRot.toFixed(2)}deg) scaleY(${wScaleY.toFixed(3)})`;
      }

      // Dust puffs on hop 1 landing & hero stomp
      const puff1 = phase(t, 0.63, 0.96);
      if (dustLeftRef.current && dustRightRef.current) {
        const show = t >= 0.63 && t <= 0.96;
        const o = show ? (1 - puff1) * 0.55 : 0;
        const spread = easeOutCubic(puff1) * 48 * jumpScale;
        const sc = 0.5 + puff1 * 1.05;
        dustLeftRef.current.style.opacity = o.toFixed(3);
        dustLeftRef.current.style.transform = `translate3d(${(p1X - spread).toFixed(1)}px, ${(-puff1 * 10).toFixed(1)}px, 0) scale(${sc.toFixed(2)})`;
        dustRightRef.current.style.opacity = o.toFixed(3);
        dustRightRef.current.style.transform = `translate3d(${(p1X + spread).toFixed(1)}px, ${(-puff1 * 10).toFixed(1)}px, 0) scale(${sc.toFixed(2)})`;
      }

      const puff2 = phase(t, 2.88, 3.34);
      if (dustLandLeftRef.current && dustLandRightRef.current) {
        const show = t >= 2.88 && t <= 3.34;
        const o = show ? (1 - puff2) * 0.72 : 0;
        const spread = easeOutCubic(puff2) * 86 * jumpScale;
        const sc = 0.65 + puff2 * 1.45;
        dustLandLeftRef.current.style.opacity = o.toFixed(3);
        dustLandLeftRef.current.style.transform = `translate3d(${(homeX - spread).toFixed(1)}px, ${(-puff2 * 16).toFixed(1)}px, 0) scale(${sc.toFixed(2)})`;
        dustLandRightRef.current.style.opacity = o.toFixed(3);
        dustLandRightRef.current.style.transform = `translate3d(${(homeX + spread).toFixed(1)}px, ${(-puff2 * 16).toFixed(1)}px, 0) scale(${sc.toFixed(2)})`;
      }

      // Expressive pupil tracking
      if (pupilRef.current) {
        let px = 14;
        let py = -4;
        if (t < 1.38) {
          px = 24;
          py = -10 * arc(h1 + h2 * 0.5);
        } else if (t < 1.66) {
          px = 24 - 52 * smooth(lookL);
          py = -3;
        } else if (t < 1.92) {
          px = -28 + 62 * smooth(lookR);
          py = -8 * Math.sin(lookR * Math.PI);
        } else if (t < 2.1) {
          px = 34 - 16 * smooth(lookCenter);
          py = 0;
        } else if (t < 2.38) {
          px = -24 * crouch;
          py = -18 * crouch;
        } else if (t < 2.88) {
          px = -20 + 20 * leap;
          py = 14 * arc(leap);
        } else {
          // Snaps forward dead-center right at the viewer!
          px = 18 * (1 - smooth(stare));
          py = -2;
        }
        pupilRef.current.setAttribute(
          "transform",
          `translate(${px.toFixed(2)}, ${py.toFixed(2)})`,
        );
      }

      // Catchlight twinkle during the camera stare
      if (glintRef.current) {
        const twinkle =
          t >= 3.22 && t <= 3.68
            ? 1 + 0.55 * Math.sin(phase(t, 3.22, 3.68) * Math.PI)
            : 1;
        glintRef.current.setAttribute("r", (5.8 * twinkle).toFixed(2));
      }

      // Articulated eyelids (double blink + crouch squint + slow camera blink)
      const blink1 = arc(phase(t, 1.5, 1.62));
      const blink2 = arc(phase(t, 1.76, 1.87));
      const blink3 = arc(phase(t, 3.45, 3.62));
      const squint = t >= 2.1 && t < 2.38 ? 0.36 * easeOutCubic(crouch) : 0;
      const lidClose = clamp(Math.max(blink1, blink2, blink3) * 0.96 + squint);

      if (lidTopRef.current && lidBottomRef.current) {
        const h = lidClose * 98;
        lidTopRef.current.setAttribute("height", h.toFixed(2));
        lidBottomRef.current.setAttribute("y", (372 - h * 0.78).toFixed(2));
        lidBottomRef.current.setAttribute("height", (h * 0.78).toFixed(2));
      }

      if (t >= DURATION - 0.55) {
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
      motion.removeEventListener("change", onMotionChange);
    };
  }, [playKey, onDone, triggerExit]);

  if (!visible) return null;

  return (
    <div
      className="pixar-preloader"
      data-exiting={exiting}
      role="status"
      aria-live="polite"
      aria-label="Loading Exibit"
    >
      {/* Dynamic studio radial spotlight */}
      <div className="pixar-spot" ref={spotRef} aria-hidden="true" />

      {/* Minimal top bar */}
      <div className="pixar-meta" aria-hidden="true">
        <span className="pixar-dot" />
        <span>EXIBIT</span>
      </div>

      {/* Main studio stage */}
      <div className="pixar-stage" ref={stageRef}>
        <div className="pixar-lockup-box" ref={lockupBoxRef}>
          {/* Subtle floor horizon line */}
          <div className="pixar-floor" aria-hidden="true" />

          {/* Exact "Exibit" wordmark sliced cleanly from the real lockup.png */}
          <div className="pixar-word-wrap" ref={wordRef} aria-hidden="true">
            <Image
              src="/brand/lockup.png"
              alt=""
              width={1465}
              height={320}
              className="pixar-word-img"
              priority
              draggable={false}
            />
          </div>

          {/* Ground contact shadow anchored directly under the X-eye home slot */}
          <div className="pixar-shadow" ref={shadowRef} aria-hidden="true" />

          {/* Dust puffs anchored at the baseline */}
          <div className="pixar-dust" ref={dustLeftRef} aria-hidden="true" />
          <div className="pixar-dust" ref={dustRightRef} aria-hidden="true" />
          <div
            className="pixar-dust pixar-dust-lg"
            ref={dustLandLeftRef}
            aria-hidden="true"
          />
          <div
            className="pixar-dust pixar-dust-lg"
            ref={dustLandRightRef}
            aria-hidden="true"
          />

          {/* Glossy Pixar X-Eye hero actor anchored directly over the X-eye home slot */}
          <div className="pixar-actor" ref={actorRef} aria-hidden="true">
            <svg
              viewBox="70 148 510 322"
              className="pixar-actor-svg"
              overflow="visible"
            >
              <defs>
                <linearGradient
                  id="pixarOrangeBody"
                  x1="12%"
                  y1="4%"
                  x2="86%"
                  y2="96%"
                >
                  <stop offset="0%" stopColor="#ff6c36" />
                  <stop offset="38%" stopColor="#ff3b00" />
                  <stop offset="88%" stopColor="#d92900" />
                  <stop offset="100%" stopColor="#b82000" />
                </linearGradient>

                <radialGradient
                  id="pixarSpec"
                  cx="34%"
                  cy="18%"
                  r="56%"
                  fx="30%"
                  fy="14%"
                >
                  <stop offset="0%" stopColor="#ffffff" stopOpacity="0.44" />
                  <stop offset="45%" stopColor="#ffd9c4" stopOpacity="0.14" />
                  <stop offset="100%" stopColor="#ff3b00" stopOpacity="0" />
                </radialGradient>

                <radialGradient id="pixarSclera" cx="44%" cy="38%" r="60%">
                  <stop offset="0%" stopColor="#fffaf2" />
                  <stop offset="72%" stopColor="#f5efe3" />
                  <stop offset="100%" stopColor="#dcd2be" />
                </radialGradient>

                <clipPath id="pixarEyeClip">
                  <path d="M210 337 C248 264 395 214 460 276 C422 346 294 400 212 345 Q206 343 210 337 Z" />
                </clipPath>
              </defs>

              <path
                d="M120 154 C130 150 210 158 230 160 C270 166 284 224 338 227 C390 228 414 169 450 160 L566 151 Q581 148 574 167 C550 214 487 276 486 311 C485 349 534 386 567 402 Q572 405 566 414 L540 458 Q537 465 527 464 L440 462 C395 461 383 392 318 390 C256 388 240 458 192 461 L77 463 Q65 464 73 448 C104 389 171 346 170 312 C170 278 111 249 81 236 Q77 234 82 225 L114 161 Z"
                fill="url(#pixarOrangeBody)"
              />
              <path
                d="M120 154 C130 150 210 158 230 160 C270 166 284 224 338 227 C390 228 414 169 450 160 L566 151 Q581 148 574 167 C550 214 487 276 486 311 C485 349 534 386 567 402 Q572 405 566 414 L540 458 Q537 465 527 464 L440 462 C395 461 383 392 318 390 C256 388 240 458 192 461 L77 463 Q65 464 73 448 C104 389 171 346 170 312 C170 278 111 249 81 236 Q77 234 82 225 L114 161 Z"
                fill="url(#pixarSpec)"
              />

              <g clipPath="url(#pixarEyeClip)">
                <path
                  d="M210 337 C248 264 395 214 460 276 C422 346 294 400 212 345 Q206 343 210 337 Z"
                  fill="url(#pixarSclera)"
                />

                <g ref={pupilRef} transform="translate(14, -4)">
                  <circle cx="336" cy="306" r="38" fill="#171615" />
                  <circle cx="336" cy="306" r="24" fill="#0b0b0a" />
                  <circle
                    ref={glintRef}
                    cx="321"
                    cy="291"
                    r="5.8"
                    fill="#ffffff"
                    opacity="0.96"
                  />
                  <circle
                    cx="350"
                    cy="319"
                    r="2.7"
                    fill="#ffd2b8"
                    opacity="0.5"
                  />
                </g>

                <rect
                  ref={lidTopRef}
                  x="195"
                  y="222"
                  width="285"
                  height="0"
                  fill="#e23200"
                />
                <rect
                  ref={lidBottomRef}
                  x="195"
                  y="372"
                  width="285"
                  height="0"
                  fill="#d42c00"
                />
              </g>
            </svg>
          </div>
        </div>
      </div>

      {/* Slim studio footer */}
      <div className="pixar-footer">
        <div className="pixar-progress-track" aria-hidden="true">
          <div className="pixar-progress-bar" ref={progressRef} />
        </div>
        <button type="button" className="pixar-skip" onClick={triggerExit}>
          <SkipForward size={14} />
          Skip
        </button>
      </div>
    </div>
  );
}
