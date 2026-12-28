/** The product in one sentence. The words light up as the page scrolls. */
export const STATEMENT =
  "When a cloud service fails, Exhibit finds the likely cause, shows you the evidence, and waits for your approval before anything changes.";

/** The order of the features is the order of the layers, top to bottom. */
export const FEATURES = [
  { name: "Ranked causes", text: "Up to three likely causes, in order, so you know where to look first.", image: "ranked", alt: "Three blocks in copper, amber glass and graphite, from tall to short" },
  { name: "Evidence for every claim", text: "Each claim links to the metric, log or trace behind it. Anything without proof is marked as a guess.", image: "evidence", alt: "Glass plates engraved with log lines, a trace and a rising metric" },
  { name: "Fault DNA", text: "The smallest set of evidence that tells one cause from another.", image: "dna", alt: "A board of copper pins with four raised above the rest" },
  { name: "Honest uncertainty", text: "When the evidence isn’t enough, Exhibit says so and lists what is missing.", image: "uncertain", alt: "A copper ring with one section left as clear glass" },
  { name: "Human approval", text: "Exhibit proposes a fix and checks it first. Nothing runs until a person approves.", image: "approve", alt: "A single copper button set in a graphite plate" },
  { name: "Recovery checks", text: "After a fix, it keeps watching the service and warns you if the problem returns.", image: "recover", alt: "A copper line that swings sharply, then runs smooth" },
] as const;

export const TECHNOLOGIES = [
  ["Gemini", "Reasoning"],
  ["Google ADK", "AI agents"],
  ["FastAPI", "Backend"],
  ["Next.js", "Interface"],
  ["Kubernetes", "Services and changes"],
  ["Prometheus", "Metrics"],
  ["Loki", "Logs"],
  ["Jaeger", "Traces"],
  ["OpenTelemetry", "Signal collection"],
] as const;

/** Add an href to a member to turn the name into a link. */
export const TEAM: { name: string; href?: string }[] = [
  { name: "Adarsh Kumar" },
  { name: "Arnav Paniya" },
  { name: "Adithya S P" },
  { name: "Deepak Kumar" },
];
