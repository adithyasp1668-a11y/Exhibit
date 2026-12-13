import Benchmark from "@/components/Benchmark";
import ReviewLab from '@/components/ReviewLab';
import Link from "next/link";
import ExhibitBrand from "@/components/ExhibitBrand";
import EvidenceStack from "@/components/EvidenceStack";
import ServiceNetwork from "@/components/ServiceNetwork";
import InvestigationReplay from "@/components/InvestigationReplay";
import { SEED_EXHIBITS, SEED_INCIDENTS } from "@/mock/seed";
import styles from "./landing.module.css";

function Arrow({ external = false }) {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={external ? "M5 19 19 5M6 5h13v13" : "M3 12h17m-7-7 7 7-7 7"} />
    </svg>
  );
}

function Navigation() {
  return (
    <header className={styles.header}>
      <nav aria-label="Main" className={styles.nav}>
        <Link href="/"><ExhibitBrand /></Link>
        <div className={styles.links}>
          <a href="#walkthrough">Walkthrough</a>
          <a href='#review'>Review</a>
          <a href="#benchmark">Benchmark</a>
          <a href="https://github.com/arnavpaniya/Exhibit" target="_blank" rel="noopener noreferrer">
            GitHub <Arrow external />
          </a>
        </div>
        <Link href="/incidents" className={styles.launch}>Open app <Arrow external /></Link>
      </nav>
    </header>
  );
}

function SampleCase({ mock }) {
  const incident = SEED_INCIDENTS.find(item => item.id === "INC-2026-041");
  const trace = SEED_EXHIBITS["TRACE-2"];
  const catalog = trace.spans.find(span => span.service === "productcatalogservice");
  return (
    <section id="sample" aria-labelledby="case-heading" className={styles.sample}>
      <div className={styles.sampleTitle}>
        <h2 id="case-heading">Sample case <span>{incident.id}</span></h2>
        {mock && <Link href={`/incidents/${incident.id}`}>Inspect case <Arrow /></Link>}
      </div>
      <div className={styles.readout}>
        <div>
          <p><i className={styles.red} />Frontend alert</p>
          <strong>{parseInt(incident.observed_value, 10)} <small>ms</small></strong>
          <span>p95 latency · 250 ms threshold</span>
        </div>
        <div>
          <p><i />Trace evidence</p>
          <strong>{catalog.duration_ms} <small>ms</small></strong>
          <span>Time spent in GetProduct</span>
        </div>
        <div>
          <p><i className={styles.violet} />Suspected cause</p>
          <strong>Product catalog</strong>
          <span>Network delay · Awaiting review</span>
        </div>
      </div>
      <InvestigationReplay
        incident={incident}
        trace={trace}
        metric={SEED_EXHIBITS["MET-3"]}
        log={SEED_EXHIBITS["LOG-17"]}
        event={SEED_EXHIBITS["EVT-1"]}
        mock={mock}
      />
    </section>
  );
}

export default function LandingPage() {
  const mock = process.env.NEXT_PUBLIC_MOCK === "1";
  return (
    <div id="top" className={styles.landing}>
      <a className={styles.skip} href="#content">Skip to content</a>
      <Navigation />
      <main id="content" tabIndex={-1} className={styles.main}>
        <section className={styles.hero} aria-labelledby="landing-title">
          <div className={styles.copy}>
            <p className={styles.kicker}>
              <svg width="18" height="18" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">
                <path d="M10 0Q11 9 20 10Q11 11 10 20Q9 11 0 10Q9 9 10 0" />
              </svg>
              Incident investigation with Gemini
            </p>
            <h1 id="landing-title">Find the cause.<br /><span>Show the evidence.</span></h1>
            <p className={styles.intro}>
              Trace a cloud alert back to the service that likely caused it.
              Inspect the logs, metrics and traces behind each finding before you approve a fix.
            </p>
            <div className={styles.actions}>
              <Link href="/incidents" className={styles.primary}>Open workspace <Arrow /></Link>
              <Link href={mock ? "/incidents/INC-2026-041" : "#sample"} className={styles.secondary}>
                <svg width="17" height="17" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
                  <path d="M3 3h6l2 2h6v12H3zM6 9h8m-8 4h5" />
                </svg>
                {mock ? "Explore sample case" : "View sample case"}
              </Link>
            </div>
          </div>
          <div className={styles.art}>
            <ServiceNetwork trace={SEED_EXHIBITS["TRACE-2"]}>
              <EvidenceStack />
            </ServiceNetwork>
          </div>
        </section>
        <SampleCase mock={mock} />
        <ReviewLab
          incident={SEED_INCIDENTS.find(item => item.id === "INC-2026-040")}
          change={SEED_EXHIBITS["CHG-4"]}
          log={SEED_EXHIBITS["LOG-22"]}
          metric={SEED_EXHIBITS["MET-9"]}
        />
        <Benchmark mock={mock} />
      </main>
      <footer className={styles.end}>
        <a href="#top">Back to top ↑</a>
        <Link href="/incidents" className={styles.launch}>Open workspace <Arrow /></Link>
      </footer>
    </div>
  );
}
