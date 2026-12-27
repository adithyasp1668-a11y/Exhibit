import Image from "next/image";
import Link from "next/link";
import { Example } from "./example";
import { Footer } from "./footer";
import { Intro } from "./intro";
import { LogEye } from "./log-eye";
import { ServiceMap } from "./service-map";
import { PortReplay } from "./port-replay";

import { Eyeball, WatchingMark } from "./depth";
import { FeatureTour } from "./feature-tour";
import { ReplayIntro } from "./intro";
import { Parcels } from "./parcels";

const FAQ = [
  [
    "What can I report?",
    "Describe a service failure in your own words. Add a service name, severity, time and any measurements you have. The current investigation engine recognizes latency, crashes, memory exhaustion, configuration errors, CPU saturation and downstream failures.",
  ],
  [
    "Where does the evidence come from?",
    "The backend can query Prometheus for metrics, Loki for logs, Jaeger for request traces and Kubernetes for events and deployment changes. Coverage depends on your configured sources.",
  ],
  [
    "What does Gemini actually do?",
    "Gemini requests relevant observations and ranks possible explanations. Exibit links claims to retained evidence so you can inspect what supports a finding and what is still missing.",
  ],
  [
    "Can Exibit change a running service?",
    "Only a supported repair can go through the action controls. A reviewer checks the proposed command and its dry run, then explicitly approves or blocks the change. Approval can trigger execution in the current workspace.",
  ],
  [
    "What if a source or Gemini is unavailable?",
    "The case can show an unavailable source, an inconclusive result or a failed investigation. Check the retained evidence and restore missing access before investigating again.",
  ],
  [
    "Can I try this locally?",
    "Yes. The repository includes a simulator for practice incidents. The workspace labels simulated data, and the examples on this page retell a recorded test with a simpler mistake.",
  ],
];
const TEAM = ["Adarsh Kumar", "Arnav Paniya", "Adithya S P", "Deepak Kumar"];

function OpenWorkspace() {
  return (
    <Link href="/overview" prefetch={false} className="lp-button">
      Open the workspace
    </Link>
  );
}

export function LandingPage() {
  return (
    <>
      <Intro />
      <div className="lp">
        <header className="lp-bar">
          <Link href="/" aria-label="Exibit home">
            <Image
              src="/brand/lockup.png"
              alt="Exibit"
              width={1465}
              height={320}
              sizes="150px"
              loading="eager"
            />
          </Link>
          <nav aria-label="On this page">
            <a href="#how">How it works</a>
            <a href="#features">Features</a>
            <a href="#different">Recovery</a>
            <a href="#faq">FAQ</a>
            <a href="#team">Team</a>
          </nav>
          <Link href="/overview" prefetch={false} className="lp-nav-link">
            Workspace ↗
          </Link>
          <span className="lp-progress" aria-hidden="true" />
        </header>

        <main>
          <section className="lp-hero">
            <h1>
              Trace the failure.
              <br />
              Choose the fix.
            </h1>
            <LogEye />
            <p className="lp-hero-hint">
              Example logs from a checkout outage.{" "}
              <span>Move across the eye to read any line.</span>
            </p>
            <div className="lp-hero-lead">
              <p>
                Follow a failed request across services. Inspect Gemini’s
                evidence, challenge the diagnosis and approve a fix when you’re
                ready.
              </p>
              <OpenWorkspace />
            </div>
          </section>

          <FeatureTour />
          <section className="stack-band" aria-label="Technology stack">
            {[
              ["Gemini", "weighs the causes"],
              ["Prometheus", "metrics"],
              ["Jaeger", "request traces"],
              ["Loki", "logs"],
              ["Kubernetes", "events and updates"],
              ["OpenTelemetry", "collects the signals"],
            ].map(([name, role]) => (
              <span key={name}>
                {name}
                <small>{role}</small>
              </span>
            ))}
          </section>
          <PortReplay />
          <section className="lp-how" id="how">
            <p className="story-label">Service dependencies</p>
            <div className="story-split">
              <h2>Follow the request.</h2>
              <p>
                Explore this simulated shop. Follow checkout’s call to payment
                and see how a configuration error can surface in another
                service.
              </p>
            </div>
            <ServiceMap />
          </section>
          <section className="lp-answer" id="answer">
            <p className="story-label">Evidence review</p>
            <div className="story-split">
              <h2>Check the diagnosis.</h2>
              <p>
                Inspect the findings from a recorded checkout simulation, retold
                with a simpler mistake. Select a claim to open its evidence.
                Outlined text marks a hypothesis.
              </p>
            </div>
            <Example />
          </section>
          <section className="story-decision" id="different">
            <div className="decision-ask">
              <p className="story-label">Human review</p>
              <h2>
                Would you retry
                <br />
                the shipment?
              </h2>
              <p>
                Payment succeeded. Shipping timed out. A second attempt could
                send the same order twice. What does the evidence say?
              </p>
            </div>
            <Parcels />
            <div className="decision-paths">
              <details name="shipment">
                <summary>Dispatch is uncertain</summary>
                <p>
                  Pause the retry. Check the original order and carrier records
                  for a shipment or tracking number. A timeout leaves the
                  outcome unknown.
                </p>
              </details>
              <details name="shipment">
                <summary>Rejected before dispatch</summary>
                <p>
                  Check the receipt, current order and shipping availability. If
                  the order is eligible, review a shipping-only retry
                  separately. Verify one shipment and the unchanged payment
                  afterward.
                </p>
              </details>
            </div>
          </section>
          <section className="story-guide questions" id="faq">
            <div>
              <p className="story-label">FAQ</p>
              <h2>
                Questions
                <br />
                before you start?
              </h2>
              <a href="https://github.com/arnavpaniya/Exhibit">
                View repository ↗
              </a>
            </div>
            <div>
              {FAQ.map(([question, answer]) => (
                <details name="faq" key={question}>
                  <summary>{question}</summary>
                  <p>{answer}</p>
                </details>
              ))}
            </div>
          </section>
          <section className="story-team" id="team">
            <p className="story-label">Built in Bengaluru</p>
            <h2>Team Telepath</h2>
            <ul>
              {TEAM.map((name) => (
                <li key={name}>
                  <Eyeball />
                  {name}
                </li>
              ))}
            </ul>
          </section>
        </main>
        <section className="closing-mark">
          <h2>Bring your next incident.</h2>
          <div>
            <OpenWorkspace />
            <ReplayIntro />
          </div>
          <WatchingMark />
        </section>
        <Footer />
      </div>
    </>
  );
}
