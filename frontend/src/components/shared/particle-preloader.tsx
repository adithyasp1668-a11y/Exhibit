import type { CSSProperties } from "react";
import "./particle-preloader.css";

const particles = Array.from({ length: 36 }, (_, index) => ({
  angle: `${index * 137.508}deg`,
  radius: `${23 + ((index * 17) % 49)}px`,
  delay: `${-(index * 71 % 1600)}ms`,
  size: index % 6 === 0 ? "4px" : "2px",
}));

export function ParticlePreloader({
  label,
  intro = false,
}: {
  label: string;
  intro?: boolean;
}) {
  return (
    <div className={intro ? "particle-preloader particle-preloader--intro" : "particle-preloader"} role="status">
      <div className="particle-preloader__field" aria-hidden="true">
        <span className="particle-preloader__core" />
        {particles.map((particle) => (
          <span
            className="particle-preloader__ray"
            key={particle.angle}
            style={{
              "--angle": particle.angle,
              "--radius": particle.radius,
              "--delay": particle.delay,
              "--size": particle.size,
            } as CSSProperties}
          >
            <span className="particle-preloader__dot" />
          </span>
        ))}
      </div>
      <span>{label}</span>
    </div>
  );
}
