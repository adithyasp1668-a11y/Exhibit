"use client";
import { useEffect, useRef } from "react";

const REST = 0.03;
const PUSH = 80;

/**
 * Loose dots that gather into Exhibit's eye and make way for the pointer.
 * It only draws while something moves, so it costs nothing at rest.
 */
export function ParticleEye({
  className,
  dots = 260,
  iris = true,
  lid,
  accent,
}: {
  className?: string;
  dots?: number;
  /** Leave the middle open when words sit inside the eye. */
  iris?: boolean;
  lid: string;
  accent: string;
}) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current;
    const pen = canvas?.getContext("2d");
    if (!canvas || !pen) return;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)");
    const lids = iris ? Math.round(dots * 0.6) : dots;
    // Position, speed and home of each dot, plus its size.
    const x = new Float32Array(dots);
    const y = new Float32Array(dots);
    const vx = new Float32Array(dots);
    const vy = new Float32Array(dots);
    const hx = new Float32Array(dots);
    const hy = new Float32Array(dots);
    const size = new Float32Array(dots);
    let width = 0;
    let height = 0;
    let frame = 0;
    let seen = true;
    let placed = false;
    let px = -9999;
    let py = -9999;
    let lookX = 0;
    let lookY = 0;

    const layout = () => {
      const scale = Math.min(window.devicePixelRatio || 1, 2);
      width = canvas.clientWidth;
      height = canvas.clientHeight;
      if (!width || !height) return;
      canvas.width = Math.round(width * scale);
      canvas.height = Math.round(height * scale);
      pen.setTransform(scale, 0, 0, scale, 0, 0);
      const halfH = iris ? height * 0.34 : height * 0.46;
      const halfW = iris ? Math.min(width * 0.46, halfH * 2.3) : width * 0.48;
      const cx = iris ? halfW + 6 : width / 2;
      const cy = height / 2;
      for (let i = 0; i < dots; i++) {
        const loose = Math.random() ** 3;
        const side = Math.random() < 0.5 ? -1 : 1;
        if (i < lids) {
          const along = (i / lids) * 4 - 1;
          const upper = along <= 1;
          const at = upper ? along : along - 2;
          const curve = Math.cos((at * Math.PI) / 2) ** 0.85;
          hx[i] = cx + at * halfW + side * loose * 9;
          hy[i] = cy + (upper ? -1 : 1) * curve * halfH + side * loose * 12;
        } else {
          const angle = i * 2.39996;
          const ring = 0.36 + 0.4 * Math.sqrt((i - lids) / Math.max(1, dots - lids));
          hx[i] = cx + Math.cos(angle) * halfH * ring;
          hy[i] = cy + Math.sin(angle) * halfH * ring;
        }
        size[i] = 0.9 + loose * 1.5;
        if (!placed) {
          x[i] = Math.random() * width;
          y[i] = Math.random() * height;
        }
      }
      placed = true;
    };

    const draw = () => {
      pen.clearRect(0, 0, width, height);
      pen.fillStyle = lid;
      for (let i = 0; i < dots; i++) {
        if (i === lids) pen.fillStyle = accent;
        pen.beginPath();
        pen.arc(x[i], y[i], size[i], 0, 6.2832);
        pen.fill();
      }
    };

    const step = () => {
      frame = 0;
      let moving = false;
      for (let i = 0; i < dots; i++) {
        const looks = i >= lids;
        let ax = (hx[i] + (looks ? lookX : 0) - x[i]) * 0.018;
        let ay = (hy[i] + (looks ? lookY : 0) - y[i]) * 0.018;
        const dx = x[i] - px;
        const dy = y[i] - py;
        const far = dx * dx + dy * dy;
        if (far < PUSH * PUSH && far > 0.01) {
          const near = Math.sqrt(far);
          const force = ((PUSH - near) / PUSH) * 1.1;
          ax += (dx / near) * force;
          ay += (dy / near) * force;
        }
        vx[i] = (vx[i] + ax) * 0.86;
        vy[i] = (vy[i] + ay) * 0.86;
        x[i] += vx[i];
        y[i] += vy[i];
        if (Math.abs(vx[i]) + Math.abs(vy[i]) > REST) moving = true;
      }
      draw();
      if (moving) wake();
    };
    const wake = () => {
      if (!frame && seen && !still.matches) frame = requestAnimationFrame(step);
    };
    const settle = () => {
      layout();
      if (still.matches) {
        cancelAnimationFrame(frame);
        frame = 0;
        x.set(hx);
        y.set(hy);
        draw();
      } else {
        draw();
        wake();
      }
    };
    const point = (event: PointerEvent) => {
      if (still.matches || !seen) return;
      const box = canvas.getBoundingClientRect();
      // Touch has no hover, so a tap must not leave a hole behind.
      const touch = event.pointerType === "touch";
      px = touch ? -9999 : event.clientX - box.left;
      py = touch ? -9999 : event.clientY - box.top;
      const ax = event.clientX - box.left - width / 2;
      const ay = event.clientY - box.top - height / 2;
      const far = Math.hypot(ax, ay) || 1;
      const reach = Math.min(1, far / 300) * height * 0.1;
      lookX = (ax / far) * reach * 2;
      lookY = (ay / far) * reach * 0.6;
      wake();
    };
    const away = () => {
      px = py = -9999;
      lookX = lookY = 0;
      wake();
    };
    const resize = new ResizeObserver(settle);
    resize.observe(canvas);
    const watch = new IntersectionObserver(([entry]) => {
      seen = entry.isIntersecting;
      if (seen) wake();
    });
    watch.observe(canvas);
    window.addEventListener("pointermove", point, { passive: true });
    document.documentElement.addEventListener("pointerleave", away);
    still.addEventListener("change", settle);
    return () => {
      cancelAnimationFrame(frame);
      resize.disconnect();
      watch.disconnect();
      window.removeEventListener("pointermove", point);
      document.documentElement.removeEventListener("pointerleave", away);
      still.removeEventListener("change", settle);
    };
  }, [dots, iris, lid, accent]);
  return <canvas ref={ref} className={className} aria-hidden="true" />;
}
