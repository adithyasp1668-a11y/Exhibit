import Image from "next/image";
import Link from "next/link";
import { Example } from "./example";
import { Footer } from "./footer";
import { Intro } from "./intro";
import { LogEye } from "./log-eye";
import { ServiceMap } from "./service-map";
import { SreWorkstationSection } from "@/components/figures/sre-workstation/sre-section";

const FEATURES = [
  { name: "Finds the likely cause", text: "You get up to three possible causes, ranked by how sure it is." },
  { name: "Opens the evidence", text: "Pick a finding to see the record behind it, not a summary of it." },
  { name: "Suggests a fix", text: "Often that means undoing the last update or restarting a service." },
  { name: "Rehearses it first", text: "The change is tried out without touching the running app." },
  { name: "Checks that it worked", text: "An incident stays open until the app is confirmed healthy again." },
  { name: "Keeps the case file", text: "The alert, the evidence and every decision stay together for later." },
];

const DIFFERENCES = [
  { name: "It tells facts from guesses.", text: "If there’s no record behind a finding, Exibit labels it a guess." },
  { name: "It can’t act alone.", text: "A person approves every change, and it can’t be the one who raised the alert." },
  { name: "It admits what’s missing.", text: "When evidence is unavailable, it says so and doesn’t suggest a fix." },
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
            <Image src="/brand/lockup.png" alt="Exibit" width={1465} height={320} sizes="150px" loading="eager" />
          </Link>
          <nav aria-label="On this page">
            <a href="#how">How it works</a>
            <a href="#features">What it does</a>
            <a href="#different">What’s different</a>
            <a href="#team">Team</a>
          </nav>
          <Link href="/overview" prefetch={false} className="lp-nav-link">
            Workspace ↗
          </Link>
        </header>

        <main>
          <section className="lp-hero">
            <h1>
              Something broke.
              <br />
              Look here.
            </h1>
            <LogEye />
            <p className="lp-hero-hint">
              Logs from a simulated checkout outage. <span>Move across the eye to read any line.</span>
            </p>
            <div className="lp-hero-lead">
              <p>
                Exibit investigates a production alert, names the likely cause, and shows you the record behind each claim.
              </p>
              <OpenWorkspace />
            </div>
          </section>

          <section className="lp-about" id="about">
            <h2>An investigator for broken apps.</h2>
            <p className="lp-text">
              When an online service fails, someone has to dig through thousands of messages to find out why. Exibit does
              that search in seconds, using Google’s Gemini, and gives you an answer you can check.
            </p>
          </section>

          <SreWorkstationSection />

          <section className="lp-how" id="how">
            <h2>One bad update can stop a whole shop.</h2>
            <p className="lp-text">
              An online shop is many small services passing work along. When one breaks, the trouble often shows up
              somewhere else.
            </p>
            <ServiceMap />
          </section>

          <section className="lp-answer" id="answer">
            <h2>Here’s the answer it gave.</h2>
            <p className="lp-text">
              This is from one of our test outages, and it took 5.4 seconds. Solid lines have evidence behind them. The
              outlined one is a guess. Choose any line to see why.
            </p>
            <Example />
          </section>

          <section className="lp-features" id="features">
            <h2>From alert to fixed.</h2>
            <ul>
              {FEATURES.map((feature) => (
                <li key={feature.name}>
                  <h3>{feature.name}</h3>
                  <p>{feature.text}</p>
                </li>
              ))}
            </ul>
          </section>

          <section className="lp-different" id="different">
            <h2>An answer you can check.</h2>
            <p className="lp-text">
              We broke a practice shop in twelve different ways, then asked what went wrong. Exibit got them all. The same
              AI, given only the shop’s raw messages, got one.
            </p>
            <Score right={12} name="Exibit" />
            <Score right={1} name="The same AI on its own" />
            <p className="lp-small">
              One test per fault, in December 2026, on a practice system. It’s an early result, and real systems are messier.
            </p>
            <ul className="lp-reasons">
              {DIFFERENCES.map((difference) => (
                <li key={difference.name}>
                  <h3>{difference.name}</h3>
                  <p>{difference.text}</p>
                </li>
              ))}
            </ul>
          </section>

          <section className="lp-today" id="today">
            <h2>The first version.</h2>
            <div>
              <h3>Working now</h3>
              <p>Investigating a practice online shop made of eleven services.</p>
              <p>Four kinds of trouble: slowdowns, crashes, memory problems and wrong settings.</p>
              <p>Evidence, review and approval for every case.</p>
            </div>
            <div>
              <h3>Coming next</h3>
              <p>Live cases inside the workspace.</p>
              <p>Grouping alerts that belong to the same problem.</p>
              <p>Drafting the report once an incident is over.</p>
            </div>
          </section>

          <section className="lp-team" id="team">
            <h2>Team Telepath</h2>
            <ul>
              {TEAM.map((name) => (
                <li key={name}>{name}</li>
              ))}
            </ul>
          </section>
        </main>
        <Footer />
      </div>
    </>
  );
}

function Score({ right, name }: { right: number; name: string }) {
  return (
    <div className="lp-score">
      <p>
        <strong>{right} of 12</strong> {name}
      </p>
      <div aria-hidden="true">
        {Array.from({ length: 12 }, (_, i) => (
          <span key={i} data-right={i < right} />
        ))}
      </div>
    </div>
  );
}
