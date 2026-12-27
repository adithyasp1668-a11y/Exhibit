"use client";

import { useRef, useState } from "react";
import {
  motion,
  useMotionValue,
  useScroll,
  useSpring,
  useTransform,
} from "framer-motion";
import { Dots, Line, Solid, Wire } from "@/components/iso/react/draw";
import { AmbientSignalBg } from "@/components/landing/ambient-signal-bg";
import { SRE_GEO, VIEW_H, VIEW_W } from "./geometry";
import "@/components/iso/iso.css";

type ScreenMode = "alert" | "tracing" | "verified";

const MODES: { id: ScreenMode; label: string; readout: string; accent: string }[] = [
  { id: "alert", label: "Alert", readout: "12 signals · noisy", accent: "#ff3b00" },
  { id: "tracing", label: "Tracing", readout: "origin isolating…", accent: "#f59e0b" },
  { id: "verified", label: "Verified", readout: "cause proven · calm", accent: "#22c55e" },
];

export function SreWorkstationSection() {
  const sectionRef = useRef<HTMLElement>(null);
  const [mode, setMode] = useState<ScreenMode>("tracing");

  // Scroll-linked multi-layer parallax
  const { scrollYProgress } = useScroll({
    target: sectionRef,
    offset: ["start end", "end start"],
  });
  const bgY = useTransform(scrollYProgress, [0, 1], [-48, 48]);
  const headerY = useTransform(scrollYProgress, [0, 1], [24, -32]);
  const plateY = useTransform(scrollYProgress, [0, 1], [54, -54]);
  const plateScale = useTransform(scrollYProgress, [0, 0.45, 1], [0.94, 1.015, 0.97]);
  const chipLeftY = useTransform(scrollYProgress, [0, 1], [70, -80]);
  const chipRightY = useTransform(scrollYProgress, [0, 1], [-40, 74]);

  // Tactile spring-damped 3D mouse tilt on the isometric plate
  const mx = useMotionValue(0);
  const my = useMotionValue(0);
  const rotateY = useSpring(useTransform(mx, [-0.5, 0.5], [-4.5, 4.5]), {
    stiffness: 180,
    damping: 22,
  });
  const rotateX = useSpring(useTransform(my, [-0.5, 0.5], [3.8, -3.8]), {
    stiffness: 180,
    damping: 22,
  });

  const activeMeta = MODES.find((m) => m.id === mode) ?? MODES[1];

  const cycleMode = () => {
    setMode((cur) =>
      cur === "alert" ? "tracing" : cur === "tracing" ? "verified" : "alert",
    );
  };

  return (
    <section
      ref={sectionRef}
      className="sre-parallax-section"
      id="workstation"
      aria-label="Interactive isometric SRE workstation"
    >
      {/* Parallax Layer 0: real looping HD video clip + moody poster fallback + live optical pulses */}
      <motion.div
        className="sre-bg-photo"
        style={{ y: bgY }}
        aria-hidden="true"
      >
        <video
          className="sre-bg-video"
          src="/media/bg-loop.mp4"
          poster="/media/sre-atmosphere.jpg"
          autoPlay
          loop
          muted
          playsInline
          preload="metadata"
        />
        <div className="sre-bg-scrim" />
      </motion.div>
      <AmbientSignalBg className="sre-signal-canvas" />

      {/* Parallax Layer 1: subtle architectural grid */}
      <motion.div
        className="sre-bg-grid"
        style={{ y: bgY }}
        aria-hidden="true"
      />

      <div className="m-container sre-inner">
        {/* Parallax Layer 2: editorial header */}
        <motion.div className="sre-head" style={{ y: headerY }}>
          <p className="sre-eyebrow">
            <span className="sre-dot" />
            INSIDE THE WORKSTATION
          </p>
          <h2 className="sre-title">
            One desk. Total clarity.
          </h2>
          <p className="sre-sub">
            Built for the person sitting there at 3 AM — calm, tactile, and
            always showing what matters first.
          </p>

          <div className="sre-mode-pills" role="tablist" aria-label="Monitor state">
            {MODES.map((m) => (
              <button
                key={m.id}
                type="button"
                role="tab"
                aria-selected={mode === m.id}
                data-active={mode === m.id}
                onClick={() => setMode(m.id)}
              >
                <span
                  className="sre-pill-dot"
                  style={{ background: m.accent }}
                />
                {m.label}
              </button>
            ))}
          </div>
        </motion.div>

        {/* Parallax Layer 3: Anatomy Isometric Plate with 3D mouse tilt */}
        <div className="sre-plate-wrap">
          {/* Floating parallax callout badges */}
          <motion.div
            className="sre-float-chip sre-chip-left"
            style={{ y: chipLeftY }}
            aria-hidden="true"
          >
            <span className="sre-chip-num">01</span>
            <span>Live signal view</span>
          </motion.div>

          <motion.div
            className="sre-float-chip sre-chip-right"
            style={{ y: chipRightY }}
            aria-hidden="true"
          >
            <span className="sre-chip-num">02</span>
            <span>Human at the wheel</span>
          </motion.div>

          <motion.div
            className="iso sre-iso-shell"
            data-theme="dark"
            style={{
              y: plateY,
              scale: plateScale,
              rotateX,
              rotateY,
              transformPerspective: 1100,
            }}
            onPointerMove={(e) => {
              const r = e.currentTarget.getBoundingClientRect();
              mx.set((e.clientX - r.left) / r.width - 0.5);
              my.set((e.clientY - r.top) / r.height - 0.5);
            }}
            onPointerLeave={() => {
              mx.set(0);
              my.set(0);
            }}
            onClick={cycleMode}
          >
            <figure className="iso-figure sre-figure-card">
              <div className="iso-plate sre-plate-frame">
                <div className="iso-plate-corners" aria-hidden="true">
                  <span className="iso-plate-corner" data-corner="fig">
                    FIG 01
                  </span>
                  <span className="iso-plate-corner" data-corner="title">
                    SRE Workstation
                  </span>
                  <span className="iso-plate-corner" data-corner="hint">
                    Click to cycle · Move to tilt
                  </span>
                  <span className="iso-plate-corner" data-corner="readout">
                    {activeMeta.readout}
                  </span>
                </div>

                <svg
                  className="iso-svg sre-svg"
                  viewBox={`0 0 ${VIEW_W} ${VIEW_H}`}
                  role="img"
                  aria-label="Isometric illustration of an SRE sitting at a dual-monitor system and working"
                >
                  {/* 1. Bench base & feet */}
                  {SRE_GEO.baseFeet.map((f, i) => (
                    <Solid key={`bf-${i}`} paths={f} tone="lo" crease="faint" />
                  ))}
                  <Solid
                    paths={SRE_GEO.basePlate}
                    tone="lo"
                    crease="faint"
                    halo
                  />
                  <Line d={SRE_GEO.baseGroove} tone="faint" />
                  <Line d={SRE_GEO.rulerTicks.minor} tone="lo" />
                  <Line d={SRE_GEO.rulerTicks.major} tone="mid" />
                  <Dots points={SRE_GEO.baseScrews} size={1.1} tone="mid" />
                  <Solid paths={SRE_GEO.chairMat} tone="faint" flat />

                  {/* 2. Desk legs, feet, rear brace & under-desk cables */}
                  {SRE_GEO.deskFeet.map((f, i) => (
                    <Solid key={`df-${i}`} paths={f} tone="lo" crease="faint" />
                  ))}
                  {SRE_GEO.deskLegs.slice(0, 2).map((l, i) => (
                    <Solid key={`dlb-${i}`} paths={l} tone="mid" crease="faint" />
                  ))}
                  <Solid paths={SRE_GEO.rearBrace} tone="lo" crease="faint" />
                  <Wire
                    from={SRE_GEO.cablePower[0]}
                    to={SRE_GEO.cablePower[SRE_GEO.cablePower.length - 1]}
                    via={SRE_GEO.cablePower.slice(1, -1)}
                    tone="lo"
                    flow
                  />
                  <Wire
                    from={SRE_GEO.cableDisplay[0]}
                    to={SRE_GEO.cableDisplay[SRE_GEO.cableDisplay.length - 1]}
                    via={SRE_GEO.cableDisplay.slice(1, -1)}
                    tone="mid"
                  />

                  {/* 3. Under-desk SRE system tower with pulsing LEDs */}
                  {SRE_GEO.towerFeet.map((f, i) => (
                    <Solid key={`tf-${i}`} paths={f} tone="lo" crease="faint" />
                  ))}
                  <Solid paths={SRE_GEO.towerBody} tone="mid" crease="faint" />
                  {SRE_GEO.towerFrontVents.map((v, i) => (
                    <Line key={`tv-${i}`} d={v} tone="lo" />
                  ))}
                  <Solid paths={SRE_GEO.towerPowerBtn} tone="hi" lit />
                  <Dots points={SRE_GEO.towerLedPos} size={1.25} tone="hi" pulse />

                  {/* Front desk legs */}
                  {SRE_GEO.deskLegs.slice(2).map((l, i) => (
                    <Solid key={`dlf-${i}`} paths={l} tone="mid" crease="faint" />
                  ))}

                  {/* 4. Desk tabletop, mat, screws & grommet */}
                  <Solid paths={SRE_GEO.deskTop} tone="mid" crease="lo" />
                  <Solid paths={SRE_GEO.deskMat} tone="lo" flat />
                  <Dots points={SRE_GEO.deskScrews} size={1} tone="mid" />
                  <Solid paths={SRE_GEO.grommet} tone="lo" crease="faint" />

                  {/* 5. Dual monitors + stands */}
                  <Solid paths={SRE_GEO.lampBase} tone="lo" crease="faint" />
                  <Solid paths={SRE_GEO.lampPost} tone="mid" crease="none" />
                  <Solid paths={SRE_GEO.lampHead} tone="hi" lit />

                  <Solid paths={SRE_GEO.monitorBase} tone="mid" crease="faint" />
                  <Solid paths={SRE_GEO.monitorNeck} tone="mid" crease="faint" />
                  <Solid paths={SRE_GEO.monitorCollar} tone="hi" crease="faint" />
                  <Solid paths={SRE_GEO.sideArm} tone="mid" crease="none" />
                  <Solid paths={SRE_GEO.sideMonitor} tone="hi" crease="lo" />

                  {/* Secondary vertical screen face */}
                  <g transform={SRE_GEO.sideScreenTransform}>
                    <rect x="0" y="0" width="15" height="40" rx="1.2" fill="#0d0c0b" />
                    <motion.g
                      animate={{ opacity: [0.5, 1, 0.5] }}
                      transition={{ duration: 2.6, repeat: Infinity }}
                    >
                      <rect x="2" y="5" width="9" height="2" rx="1" fill={activeMeta.accent} />
                      <rect x="2" y="10" width="11" height="1.5" rx="0.7" fill="rgba(245,239,227,0.45)" />
                      <rect x="2" y="14" width="8" height="1.5" rx="0.7" fill="rgba(245,239,227,0.3)" />
                      <rect x="2" y="18" width="10" height="1.5" rx="0.7" fill="rgba(245,239,227,0.45)" />
                      <rect x="2" y="24" width="7" height="1.5" rx="0.7" fill={activeMeta.accent} opacity="0.75" />
                      <rect x="2" y="28" width="10" height="1.5" rx="0.7" fill="rgba(245,239,227,0.32)" />
                      <rect x="2" y="32" width="6" height="1.5" rx="0.7" fill="rgba(245,239,227,0.28)" />
                    </motion.g>
                  </g>

                  {/* Primary widescreen monitor */}
                  <Solid paths={SRE_GEO.monitorBody} tone="hi" crease="lo" />
                  <g transform={SRE_GEO.monitorScreenTransform}>
                    <rect x="0" y="0" width="84" height="44" rx="1.8" fill="#0c0b0a" />
                    {/* Subtle screen top bar */}
                    <rect x="0" y="0" width="84" height="5.5" rx="1.2" fill="#1b1917" />
                    <circle cx="4.5" cy="2.8" r="1.2" fill={activeMeta.accent} />
                    <rect x="9" y="2" width="18" height="1.6" rx="0.8" fill="rgba(245,239,227,0.5)" />
                    {/* Animated waveform / trace curve */}
                    <motion.path
                      d={
                        mode === "alert"
                          ? "M 5 28 L 18 28 L 24 14 L 31 33 L 38 11 L 46 31 L 54 16 L 62 29 L 79 28"
                          : mode === "tracing"
                            ? "M 5 28 L 22 28 L 30 16 L 38 28 L 52 28 L 59 22 L 79 22"
                            : "M 5 26 L 26 26 L 34 22 L 42 26 L 79 26"
                      }
                      fill="none"
                      stroke={activeMeta.accent}
                      strokeWidth="1.9"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      initial={{ pathLength: 0.4, opacity: 0.7 }}
                      animate={{ pathLength: 1, opacity: 1 }}
                      transition={{ duration: 0.85, ease: "easeOut" }}
                    />
                    {/* Target dot on screen */}
                    <motion.circle
                      cx={mode === "alert" ? 38 : mode === "tracing" ? 30 : 42}
                      cy={mode === "alert" ? 11 : mode === "tracing" ? 16 : 26}
                      r="2.4"
                      fill={activeMeta.accent}
                      animate={{ scale: [1, 1.55, 1], opacity: [0.85, 1, 0.85] }}
                      transition={{ duration: 1.8, repeat: Infinity }}
                    />
                    {/* Calm indicator blocks */}
                    <rect x="5" y="34" width="22" height="6" rx="1.2" fill="rgba(245,239,227,0.08)" />
                    <rect x="30" y="34" width="22" height="6" rx="1.2" fill="rgba(245,239,227,0.08)" />
                    <rect x="55" y="34" width="24" height="6" rx="1.2" fill={activeMeta.accent} opacity="0.24" />
                  </g>

                  {/* 6. Mechanical keyboard, lit Enter key, mouse, mug + steam */}
                  <Solid paths={SRE_GEO.keyboardBase} tone="mid" crease="faint" />
                  {SRE_GEO.keycaps.map((k, i) => (
                    <Solid key={`kc-${i}`} paths={k} tone="hi" crease="none" />
                  ))}
                  <Solid paths={SRE_GEO.enterKey} tone="hi" lit />
                  <Solid paths={SRE_GEO.mouseBody} tone="mid" crease="faint" />
                  <Solid paths={SRE_GEO.mugBody} tone="hi" crease="faint" />
                  <Line d={SRE_GEO.mugHandle} tone="hi" />
                  {/* Curling animated coffee steam */}
                  <motion.path
                    d={`M ${SRE_GEO.mugSteamOrigin[0]} ${SRE_GEO.mugSteamOrigin[1]} Q ${SRE_GEO.mugSteamOrigin[0] - 4} ${SRE_GEO.mugSteamOrigin[1] - 9} ${SRE_GEO.mugSteamOrigin[0] + 2} ${SRE_GEO.mugSteamOrigin[1] - 18}`}
                    fill="none"
                    stroke="rgba(245,239,227,0.42)"
                    strokeWidth="1.4"
                    strokeLinecap="round"
                    animate={{ y: [0, -7, -14], opacity: [0, 0.7, 0] }}
                    transition={{ duration: 2.8, repeat: Infinity, ease: "easeOut" }}
                  />

                  {/* 7. Chair base, column, seat & back armrest */}
                  {SRE_GEO.chairCasters.map((c, i) => (
                    <Solid key={`cc-${i}`} paths={c} tone="lo" crease="faint" />
                  ))}
                  {SRE_GEO.chairArms.map((a, i) => (
                    <Solid key={`ca-${i}`} paths={a} tone="mid" crease="faint" />
                  ))}
                  <Solid paths={SRE_GEO.chairHub} tone="mid" crease="faint" />
                  <Solid paths={SRE_GEO.chairColumn} tone="mid" crease="none" />
                  <Solid paths={SRE_GEO.chairMech} tone="lo" crease="faint" />
                  <Solid paths={SRE_GEO.armrestBack} tone="lo" crease="faint" />
                  <Solid paths={SRE_GEO.chairSeat} tone="mid" crease="faint" />

                  {/* 8. Articulated SRE sitting & typing! */}
                  {SRE_GEO.sreShoes.map((s, i) => (
                    <Solid key={`sh-${i}`} paths={s} tone="lo" crease="faint" />
                  ))}
                  {SRE_GEO.sreShins.map((s, i) => (
                    <Solid key={`sn-${i}`} paths={s} tone="mid" crease="faint" />
                  ))}
                  {SRE_GEO.sreThighs.map((s, i) => (
                    <Solid key={`th-${i}`} paths={s} tone="mid" crease="faint" />
                  ))}

                  {/* Back typing arm */}
                  <motion.g
                    animate={{ y: [0, 1.8, 0, -1, 0] }}
                    transition={{ duration: 0.78, repeat: Infinity, ease: "easeInOut" }}
                  >
                    <Solid paths={SRE_GEO.sreArmBack} tone="hi" crease="faint" />
                    <Solid paths={SRE_GEO.sreHandBack} tone="hi" lit />
                  </motion.g>

                  {/* Breathing upper body + head with headphones */}
                  <motion.g
                    animate={{ y: [0, -2.2, 0] }}
                    transition={{ duration: 3.4, repeat: Infinity, ease: "easeInOut" }}
                  >
                    <Solid paths={SRE_GEO.sreTorso} tone="hi" crease="lo" />
                    <Solid paths={SRE_GEO.sreHoodCollar} tone="mid" crease="faint" />
                    <Solid paths={SRE_GEO.sreNeck} tone="mid" crease="none" />
                    <Solid paths={SRE_GEO.sreEarBack} tone="lo" crease="faint" />
                    <Solid paths={SRE_GEO.sreHead} tone="hi" crease="faint" />
                    <Line d={SRE_GEO.sreHeadband} tone="lit" />
                    <Solid paths={SRE_GEO.sreEarFront} tone="hi" lit />
                  </motion.g>

                  {/* Front typing arm (alternates slightly against back arm!) */}
                  <motion.g
                    animate={{ y: [0, -1.4, 0, 1.8, 0] }}
                    transition={{ duration: 0.72, repeat: Infinity, ease: "easeInOut" }}
                  >
                    <Solid paths={SRE_GEO.sreArmFront} tone="hi" crease="faint" />
                    <Solid paths={SRE_GEO.sreHandFront} tone="hi" lit />
                  </motion.g>

                  {/* 9. Chair spine, backrest & front armrest (in front of seated SRE) */}
                  <Solid paths={SRE_GEO.chairSpine} tone="lo" crease="none" />
                  <Solid paths={SRE_GEO.chairBack} tone="mid" crease="lo" />
                  <Solid paths={SRE_GEO.armrestFront} tone="mid" crease="faint" />
                </svg>
              </div>
            </figure>
          </motion.div>
        </div>
      </div>
    </section>
  );
}
