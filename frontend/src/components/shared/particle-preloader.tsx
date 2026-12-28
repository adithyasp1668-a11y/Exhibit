import type { CSSProperties } from "react";
import "./particle-preloader.css";

const orbits = [
  { radius: 34, count: 8, duration: "4s" },
  { radius: 51, count: 12, duration: "6s" },
  { radius: 69, count: 16, duration: "8s" },
];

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
        {orbits.map(({ radius, count, duration }, orbitIndex) => (
          <span
            className="particle-preloader__orbit"
            key={radius}
            style={{
              "--radius": `${radius}px`,
              "--duration": duration,
            } as CSSProperties}
          >
            {Array.from({ length: count }, (_, index) => (
              <span
                className="particle-preloader__ray"
                key={index}
                style={{
                  "--angle": `${index * 360 / count + orbitIndex * 19}deg`,
                  "--delay": `${-((index * 137 + orbitIndex * 211) % 1800)}ms`,
                } as CSSProperties}
              >
                <span className="particle-preloader__dot" />
              </span>
            ))}
          </span>
        ))}
      </div>
      <span className="particle-preloader__brand" aria-hidden="true">Exhibit</span>
      <span className="particle-preloader__label">{label}</span>
    </div>
  );
}
