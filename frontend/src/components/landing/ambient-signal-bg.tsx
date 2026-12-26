"use client";

import { useEffect, useRef } from "react";

interface Filament {
  y: number;
  amp: number;
  freq: number;
  speed: number;
  phase: number;
  alpha: number;
  width: number;
  pulseX: number;
  pulseSpeed: number;
}

export function AmbientSignalBg({ className }: { className?: string }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    let width = 0;
    let height = 0;
    let raf = 0;

    const filaments: Filament[] = Array.from({ length: 7 }, (_, i) => ({
      y: 0.14 + (i / 6) * 0.72,
      amp: 20 + (i % 3) * 18,
      freq: 0.0022 + (i % 4) * 0.0005,
      speed: 0.00028 + (i % 3) * 0.00012,
      phase: i * 1.15,
      alpha: 0.09 + (i % 3) * 0.055,
      width: i % 2 === 0 ? 1.2 : 0.85,
      pulseX: Math.random(),
      pulseSpeed: 0.065 + (i % 4) * 0.024,
    }));

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
      width = canvas.clientWidth || 1200;
      height = canvas.clientHeight || 600;
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    resize();
    const ro = new ResizeObserver(resize);
    ro.observe(canvas);

    let last = performance.now();
    const render = (now: number) => {
      const dt = Math.min((now - last) / 1000, 0.05);
      last = now;

      ctx.clearRect(0, 0, width, height);

      for (const f of filaments) {
        const baseY = f.y * height;
        ctx.beginPath();
        for (let x = 0; x <= width; x += 18) {
          const y =
            baseY +
            Math.sin(x * f.freq + now * f.speed + f.phase) * f.amp +
            Math.cos(x * f.freq * 0.5 - now * f.speed * 0.7) * (f.amp * 0.4);
          if (x === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.strokeStyle = `rgba(245, 239, 227, ${(f.alpha * 0.55).toFixed(3)})`;
        ctx.lineWidth = f.width;
        ctx.stroke();

        // Drifting warm vermilion optical signal pulse along each fiber line
        f.pulseX = (f.pulseX + f.pulseSpeed * dt) % 1.25;
        const px = (f.pulseX - 0.12) * width;
        const py =
          baseY +
          Math.sin(px * f.freq + now * f.speed + f.phase) * f.amp +
          Math.cos(px * f.freq * 0.5 - now * f.speed * 0.7) * (f.amp * 0.4);

        const grad = ctx.createRadialGradient(px, py, 0, px, py, 44);
        grad.addColorStop(0, "rgba(255, 90, 36, 0.72)");
        grad.addColorStop(0.32, "rgba(255, 59, 0, 0.22)");
        grad.addColorStop(1, "rgba(255, 59, 0, 0)");
        ctx.fillStyle = grad;
        ctx.beginPath();
        ctx.arc(px, py, 44, 0, Math.PI * 2);
        ctx.fill();

        ctx.fillStyle = "rgba(255, 230, 214, 0.85)";
        ctx.beginPath();
        ctx.arc(px, py, 1.9, 0, Math.PI * 2);
        ctx.fill();
      }

      if (!motion.matches) {
        raf = requestAnimationFrame(render);
      }
    };

    raf = requestAnimationFrame(render);
    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
    };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      className={className}
      aria-hidden="true"
    />
  );
}
