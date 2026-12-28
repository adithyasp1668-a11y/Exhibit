/** The product in one sentence. The words light up as the page scrolls. */
export const STATEMENT =
  "When a cloud service fails, Exhibit finds the likely cause, shows you the evidence, and deploys a proven fix within the limits you set. Everything else waits for a person.";

/** Key guarantees displayed beneath the hero CTA. */
export const HERO_METRICS = [
  { value: "0", label: "Automatic fixes outside your limits" },
  { value: "≤ 3", label: "Ranked causes anchored to retained telemetry" },
  { value: "Read-only", label: "Outbound connector keeps credentials inside your VPC" },
] as const;

/** The order of the features is the order of the layers, top to bottom. */
export const FEATURES = [
  { name: "Ranked causes", text: "Up to three likely causes, in order, so you know where to look first.", image: "ranked", alt: "Three blocks in copper, amber glass and graphite, from tall to short" },
  { name: "Evidence for every claim", text: "Each claim links to the metric, log or trace behind it. Anything without proof is marked as a guess.", image: "evidence", alt: "Glass plates engraved with log lines, a trace and a rising metric" },
  { name: "Fault DNA", text: "The smallest set of evidence that tells one cause from another.", image: "dna", alt: "A board of copper pins with four raised above the rest" },
  { name: "Honest uncertainty", text: "When the evidence isn’t enough, Exhibit says so and lists what is missing.", image: "uncertain", alt: "A copper ring with one section left as clear glass" },
  { name: "You set the limits", text: "Exhibit tries a fix on a copy first. It deploys only what you allowed, and asks a person about the rest.", image: "approve", alt: "A single copper button set in a graphite plate" },
  { name: "Recovery checks", text: "After a fix, it keeps watching the service and warns you if the problem returns.", image: "recover", alt: "A copper line that swings sharply, then runs smooth" },
] as const;

export const TECHNOLOGIES = [
  ["Gemini / OpenAI", "Reasoning"],
  ["Google ADK", "AI agents"],
  ["FastAPI", "Backend"],
  ["Next.js", "Interface"],
  ["Kubernetes", "Services and changes"],
  ["Prometheus", "Metrics"],
  ["Loki", "Logs"],
  ["Jaeger", "Traces"],
  ["OpenTelemetry", "Signal collection"],
] as const;

export const ARCHITECTURE_FLOW = [
  { title: "Your cluster", detail: "Metrics, logs, traces & events" },
  { title: "Read-only connector", detail: "Outbound HTTPS · no inbound ports" },
  { title: "Redaction & allowlist", detail: "Strips secrets & PII before export" },
  { title: "Evidence engine", detail: "Fault DNA & cited AI findings" },
  { title: "Approval gate", detail: "Dry-run, then a person or your limits" },
] as const;

export type IntegrationStep = {
  id: string;
  number: string;
  title: string;
  summary: string;
  duration: string;
  guarantee: string;
  fileLabel: string;
  highlights: string[];
  code: string;
};

/** Five onboarding steps grounded in docs/EXHIBIT_V2.md and .env.example. */
export const INTEGRATION_STEPS: IntegrationStep[] = [
  {
    id: "register",
    number: "01",
    title: "Register an environment",
    summary:
      "Define your workspace, region, and staging or production scope. Exchange a short-lived enrollment token for a revocable connector identity bound strictly to that environment.",
    duration: "~2 min",
    guarantee: "Scoped to one workspace & environment — revocable at any time",
    fileLabel: ".env · environment setup",
    highlights: [
      "Separate staging and production credentials",
      "Set reviewer tokens for separation of duties",
      "Rotate or revoke identities with full audit history",
    ],
    code: `# First, in a terminal: copy the baseline config with
#   cp .env.example .env
# and run this once for each secret below:
#   openssl rand -hex 32
# Then fill in .env. Commands are not run inside this file.

# Alertmanager webhook bearer token (min 32 chars)
ALERTMANAGER_TOKEN=

# Reviewer credentials (name:token pairs, a different token each)
EXHIBIT_REVIEWERS=alice:<token>,bob:<token>

# Optional role scoping per actor
EXHIBIT_ROLES="alice:operator,bob:reviewer"

# Target namespace & read-only kubeconfig
K8S_NAMESPACE=production
KUBECONFIG=/etc/exhibit/readonly.kubeconfig`,
  },
  {
    id: "connect",
    number: "02",
    title: "Connect read-only sources",
    summary:
      "Point Exhibit at your existing observability stack through outbound HTTPS and explicit allowlists. Start with Prometheus, Loki, Jaeger, OpenTelemetry, and read-only Kubernetes RBAC.",
    duration: "~5 min",
    guarantee: "Zero write permissions — no cluster-admin or deploy keys required",
    fileLabel: "infra/rbac/readonly-connector.env",
    highlights: [
      "Works with Prometheus, Loki, Jaeger & OpenTelemetry",
      "Read-only kubeconfig isolates investigation from execution",
      "Remediation uses a separate, narrowly scoped account",
    ],
    code: `# Read-only telemetry endpoints
PROMETHEUS_URL=http://prometheus.monitoring.svc:9090
LOKI_URL=http://loki.monitoring.svc:3100
JAEGER_URL=http://jaeger-query.monitoring.svc:16686

# Bounded investigation safety guardrails
MAX_TOOL_CALLS=12
MAX_ATTEMPTS=3
CONTEXT_BUDGET_TOKENS=30000
CONFIDENCE_THRESHOLD=0.6

# Generate scoped read-only kubeconfig
./infra/rbac/make-kubeconfigs.sh --namespace production --mode read-only`,
  },
  {
    id: "check",
    number: "03",
    title: "Verify compatibility",
    summary:
      "Run the source health diagnostic before enabling alerts. Exhibit distinguishes available, missing, stale, and unauthorized sources separately — an unreachable source never appears healthy.",
    duration: "~1 min",
    guarantee: "Explicit unavailable states — no silent fallbacks or guessed health",
    fileLabel: "GET /api/config · diagnostics",
    highlights: [
      "Verifies metrics, logs, traces, events & reviewer setup",
      "Flags missing RBAC permissions or stale samples",
      "Confirm live source status anytime in /integrations",
    ],
    code: `{
  "environment": "production",
  "sources": {
    "prometheus":   { "status": "answered",   "latency_ms": 42 },
    "loki":         { "status": "answered",   "latency_ms": 68 },
    "jaeger":       { "status": "answered",   "latency_ms": 91 },
    "kubernetes":   { "status": "answered",   "scope": "read-only" },
    "alertmanager": { "status": "configured", "webhook": "authenticated" }
  },
  "reviewers_configured": true,
  "ai_provider": "gemini",
  "ai_providers": {
    "gemini": ["gemini-3.5-flash-lite"],
    "openai": ["gpt-4.1-mini"]
  }
}`,
  },
  {
    id: "workflows",
    number: "04",
    title: "Map business workflows",
    summary:
      "Model your ordered transaction steps in a versioned YAML file and send authenticated events with opaque evidence references. Exclude credentials, payment details, and customer PII.",
    duration: "~5 min",
    guarantee: "Idempotent event ingestion — duplicate replays never corrupt history",
    fileLabel: "workflow.yaml & POST /api/v2/events",
    highlights: [
      "Support checkout, subscriptions, marketplaces & more",
      "Distinguishes definitive rejections from timeouts",
      "Pins each transaction to its original workflow version",
    ],
    code: `# 1. Define ordered workflow steps (workflow.yaml)
id: subscription
version: 1
steps: [payment, activation]

# 2. Emit authenticated step events (POST /api/v2/events)
{
  "event_id": "evt-002",
  "transaction_id": "sub-104",
  "workflow": "subscription",
  "workflow_version": 1,
  "sequence": 2,
  "operation": "activation",
  "status": "rejected",
  "occurred_at": "2026-12-29T09:15:00Z",
  "evidence_ref": "fixture://activation/evt-002"
}`,
  },
  {
    id: "shadow",
    number: "05",
    title: "Validate in Shadow Mode",
    summary:
      "Replay a synthetic fault, inspect the correlated timeline and Fault DNA matrix, and run Shadow Mode with zero production writes. Enable policy-gated recovery only once your team trusts the evidence.",
    duration: "14-day pilot",
    guarantee: "0 production writes until you enable them",
    fileLabel: "CLI · quick local rehearsal",
    highlights: [
      "Test offline with zero API keys using ./demo.sh",
      "Measure recommendation accuracy before enabling writes",
      "Enforce two-person approval & 5-min post-fix watch",
    ],
    code: `# Try the full evidence-backed loop locally first
./demo.sh

# Or spin up the local kind cluster + fault scenarios
make up
make faults

# Compare Exhibit vs raw-log baseline on the simulator
make eval RUNS=3

# Open workspace to inspect live sources & shadow cases
open http://127.0.0.1:3000/integrations`,
  },
];

export type TierId = "basic" | "standard" | "enterprise";

export type PricingTier = {
  id: TierId;
  name: string;
  badge: string;
  priceLabel: string;
  priceDetail: string;
  description: string;
  featured?: boolean;
  ctaLabel: string;
  ctaKind: "workspace" | "request";
  highlights: string[];
  footnote: string;
};

/** Tier lineup aligned with Exhibit V2 entitlements (Basic / Standard / Enterprise). */
export const PRICING_TIERS: PricingTier[] = [
  {
    id: "basic",
    name: "Basic",
    badge: "Pilot · Read-only",
    priceLabel: "Free",
    priceDetail: "During pilot · no card required",
    description:
      "Start in Shadow Mode with read-only telemetry. Ideal for small engineering teams evaluating evidence-backed root cause analysis with zero production writes.",
    ctaLabel: "Open the workspace",
    ctaKind: "workspace",
    highlights: [
      "1 environment & up to 3 team members",
      "Limited AI investigation quota",
      "Prometheus, Loki, Jaeger & K8s read-only monitoring",
      "Shadow Mode pilot (zero writes)",
      "Limited custom workflow definitions",
      "Recovery disabled — inspection & citations only",
    ],
    footnote: "No execution credentials leave your network.",
  },
  {
    id: "standard",
    name: "Standard",
    badge: "Recommended",
    priceLabel: "Pilot access",
    priceDetail: "Indicative · validated during onboarding",
    description:
      "Full investigation workflows and policy-gated recovery for growing product teams handling live incidents, checkout flows, and multi-reviewer approvals.",
    featured: true,
    ctaLabel: "Request Standard access",
    ctaKind: "request",
    highlights: [
      "5 environments & up to 20 team members",
      "Higher AI investigation quota & fallback routing",
      "Full Fault DNA matrix & contradiction analysis",
      "Custom versioned workflows & authenticated webhooks",
      "Policy-controlled recovery with dry-run checks",
      "Two-person approval & separation of duties",
      "Optional Enterprise SSO (OIDC)",
    ],
    footnote: "Automatic fixes are off until you turn them on.",
  },
  {
    id: "enterprise",
    name: "Enterprise",
    badge: "Custom contract",
    priceLabel: "Custom",
    priceDetail: "Tailored limits, region & SLA",
    description:
      "Dedicated isolation, custom recovery adapters, and deployment flexibility for regulated teams requiring strict data residency, self-hosting, and security review.",
    ctaLabel: "Talk to the team",
    ctaKind: "request",
    highlights: [
      "Contract environment & member limits",
      "Negotiated AI quota or bring-your-own model keys",
      "Dedicated region or self-hosted deployment",
      "Enterprise SSO (OIDC / SAML) & enforced MFA",
      "Custom recovery adapters & policy replay sandbox",
      "Tamper-evident audit export & retention controls",
      "Dedicated onboarding & security review",
    ],
    footnote: "Supports isolated VPC & zero external AI transmission modes.",
  },
];

export type ComparisonRow = {
  capability: string;
  basic: string;
  standard: string;
  enterprise: string;
};

export const COMPARISON_ROWS: ComparisonRow[] = [
  { capability: "Environments / members", basic: "1 / 3", standard: "5 / 20", enterprise: "Contract limits" },
  { capability: "AI investigations", basic: "Limited quota", standard: "Higher quota", enterprise: "Negotiated / BYOK" },
  { capability: "Monitoring & Shadow Mode", basic: "Included", standard: "Included", enterprise: "Included" },
  { capability: "Fault DNA evidence matrix", basic: "Included", standard: "Included", enterprise: "Included" },
  { capability: "Custom workflows", basic: "Limited", standard: "Enabled", enterprise: "Enabled" },
  { capability: "Policy-controlled recovery", basic: "Disabled", standard: "Policy-controlled", enterprise: "Policy-controlled + custom" },
  { capability: "Two-person approval", basic: "No execution", standard: "Supported", enterprise: "Supported" },
  { capability: "Enterprise SSO", basic: "—", standard: "Optional", enterprise: "Included (OIDC / SAML)" },
  { capability: "Self-hosting / residency", basic: "Managed", standard: "Managed", enterprise: "Dedicated or self-hosted" },
  { capability: "Audit trail & export", basic: "Standard", standard: "Full history", enterprise: "Tamper-evident + SLA" },
];

/** Add an href to a member to turn the name into a link. */
export const TEAM: { name: string; href?: string }[] = [
  { name: "Adarsh Kumar" },
  { name: "Arnav Paniya" },
  { name: "Adithya S P" },
  { name: "Deepak Kumar" },
];
