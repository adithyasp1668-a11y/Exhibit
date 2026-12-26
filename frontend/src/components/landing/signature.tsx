"use client";
import Image from "next/image";
import { useEffect, useRef, useState } from "react";
import { SkipForward } from "lucide-react";

export function Signature() {
  const canvas = useRef<HTMLCanvasElement>(null);
  const stop = useRef<() => void>(() => {});
  const [playing, setPlaying] = useState(false);
  useEffect(() => {
    const motion = matchMedia("(prefers-reduced-motion: reduce)");
    const device = navigator as Navigator & {
      deviceMemory?: number;
      connection?: { saveData?: boolean };
    };
    if (
      motion.matches ||
      device.connection?.saveData ||
      (device.deviceMemory ?? 8) <= 2 ||
      (device.hardwareConcurrency || 8) <= 2
    )
      return;
    const key = "exibit-signature-seen";
    try {
      if (
        sessionStorage.getItem(key) ||
        localStorage.getItem("exibit-motion") === "reduced"
      )
        return;
    } catch {
      return;
    }
    let active = true;
    let dispose: (() => void) | undefined;
    const finish = () => {
      active = false;
      setPlaying(false);
      dispose?.();
      dispose = undefined;
    };
    stop.current = finish;
    const abortOnHide = () => {
      if (document.hidden) finish();
    };
    const abortOnMotion = () => {
      if (motion.matches) finish();
    };
    const element = canvas.current!;
    element.addEventListener("webglcontextlost", finish);
    document.addEventListener("visibilitychange", abortOnHide);
    motion.addEventListener("change", abortOnMotion);
    const deadline = performance.now() + 1800;
    // Defer claiming the session until React has committed this visit.
    queueMicrotask(() => {
      if (active) {
        try {
          sessionStorage.setItem(key, "1");
        } catch {
          active = false;
        }
      }
    });
    import("./eye-scene")
      .then(({ playEye }) => {
        if (!active || document.hidden || performance.now() > deadline) return;
        dispose = playEye(element, () => setPlaying(true), finish);
      })
      .catch(finish);
    return () => {
      active = false;
      dispose?.();
      element.removeEventListener("webglcontextlost", finish);
      motion.removeEventListener("change", abortOnMotion);
      document.removeEventListener("visibilitychange", abortOnHide);
    };
  }, []);
  return (
    <div
      className="signature"
      data-playing={playing}
      role="group"
      aria-label="Exibit brand signature"
    >
      <Image
        src="/brand/lockup.png"
        alt="Exibit"
        width={1465}
        height={320}
        className="rest-logo"
        priority
      />
      <div className="signature-stage" aria-hidden="true">
        <Image
          className="letter-e"
          src="/brand/letter-e.png"
          alt=""
          width={182}
          height={320}
        />
        <Image
          className="word-ending"
          src="/brand/word-ending.png"
          alt=""
          width={524}
          height={320}
        />
        <canvas ref={canvas} />
        <Image
          className="settled-eye"
          src="/brand/eye.png"
          alt=""
          width={515}
          height={320}
        />
      </div>
      {playing && (
        <button className="skip-signature" onClick={() => stop.current()}>
          <SkipForward size={14} /> Skip intro
        </button>
      )}
    </div>
  );
}
