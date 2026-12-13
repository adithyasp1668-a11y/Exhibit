import Link from "next/link";
import ExhibitBrand from "@/components/ExhibitBrand";
import EvidenceStack from "@/components/EvidenceStack";
import ServiceNetwork from "@/components/ServiceNetwork";
import { SEED_EXHIBITS } from "./landingSamples";
import styles from "./landing.module.css";

function Arrow() {
  return (
    <svg
      width="17"
      height="17"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M5 12h14m-6-6 6 6-6 6" />
    </svg>
  );
}

const FEATURES = [
  {
    title: "Gemini Tool-Calling Loop",
    detail: "Queries Prometheus, Jaeger, Loki and Kubernetes on demand — never raw log dumps.",
    tone: "blue",
    icon: "M4 7h16M4 12h16M4 17h10",
  },
  {
    title: "Citation-Backed Exhibits",
    detail: "Every claim links to a saved log, metric or span, separating facts from hypotheses.",
    tone: "rose",
    icon: "M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z",
  },
  {
    title: "Dry-Run Action Gate",
    detail: "Runs server-side dry runs first; remediation requires explicit Approve or Block.",
    tone: "teal",
    icon: "M12 3l7 4v5c0 5-3.5 8.5-7 9-3.5-.5-7-4-7-9V7l7-4z",
  },
  {
    title: "Server-Side Keys & Budgets",
    detail: "Keeps your Gemini API key server-side with bounded retries and token caps.",
    tone: "emerald",
    icon: "M8 11V7a4 4 0 118 0v4m-9 0h10a2 2 0 012 2v6a2 2 0 01-2 2H7a2 2 0 01-2-2v-6a2 2 0 012-2z",
  },
];

export default function LandingPage() {
  return (
    <div id="top" className={styles.landing}>
      <a className={styles.skip} href="#content">Skip to content</a>

      <header className={styles.header}>
        <nav aria-label="Main" className={styles.nav}>
          <Link href="/"><ExhibitBrand /></Link>
          <Link href="/incidents" className={styles.launch}>
            Open workspace <Arrow />
          </Link>
        </nav>
      </header>

      <main id="content" tabIndex={-1} className={styles.main}>
        <section className={styles.hero} aria-labelledby="landing-title">
          <div className={styles.copy}>
            <p className={styles.kicker}>
              <svg width="16" height="16" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">
                <path d="M10 0Q11 9 20 10Q11 11 10 20Q9 11 0 10Q9 9 10 0" />
              </svg>
              Incident investigation with Gemini
            </p>
            <h1 id="landing-title">
              Find the cause.
              <br />
              <span>Show the evidence.</span>
            </h1>
            <p className={styles.intro}>
              Trace a cloud alert back to the service that broke, inspect the exact logs, metrics
              and spans behind each finding, and dry-run every fix before approval.
            </p>

            <ul className={styles.features}>
              {FEATURES.map((item) => (
                <li key={item.title} className={styles.featureCard}>
                  <span className={`${styles.featureIcon} ${styles[item.tone]}`} aria-hidden="true">
                    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                      <path d={item.icon} />
                    </svg>
                  </span>
                  <div>
                    <h2>{item.title}</h2>
                    <p>{item.detail}</p>
                  </div>
                </li>
              ))}
            </ul>
          </div>

          <div className={styles.art}>
            <ServiceNetwork trace={SEED_EXHIBITS["TRACE-2"]}>
              <EvidenceStack />
            </ServiceNetwork>
          </div>
        </section>
      </main>
    </div>
  );
}
