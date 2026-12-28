/** Data for the Exhibit V2 SaaS landing page — grounded in docs/ARCHITECTURE.md and docs/EXHIBIT_V2.md. */

export const NAV_LINKS = [
  { href: "#product", label: "Product" },
  { href: "#autopilot", label: "Autopilot" },
  { href: "#integrate", label: "Integrate" },
  { href: "#pricing", label: "Plans" },
  { href: "#faq", label: "FAQ" },
] as const;

export const STACK_LOGOS = [
  "Kubernetes",
  "Prometheus",
  "Loki",
  "Jaeger",
  "OpenTelemetry",
  "Alertmanager",
  "Gemini",
  "OpenAI",
  "Google ADK",
  "FastAPI",
] as const;

export type BentoFeature = {
  id: string;
  tag: string;
  title: string;
  description: string;
  module: string;
  status: "Built" | "Practice only" | "Planned";
  span?: "wide";
  accent?: "dark";
};

export const BENTO_FEATURES: BentoFeature[] = [
  {
    id: "proof",
    tag: "Evidence linker",
    title: "Every claim carries its citation.",
    description:
      "Exhibit drops invalid citations automatically and marks unsupported guesses as unproven. Engineers see the exact metric, log line, trace span, and config diff behind each ranked cause.",
    module: "proof_linker.py",
    status: "Built",
    span: "wide",
  },
  {
    id: "dna",
    tag: "Fault DNA",
    title: "Smallest set of separating signals.",
    description:
      "Distinguishes competing root causes by highlighting supporting and contradicting evidence. When signals are missing, Exhibit abstains instead of inventing confidence.",
    module: "member3/intelligence/dna.py",
    status: "Built",
  },
  {
    id: "autopilot",
    tag: "Controlled autopilot",
    title: "Auto-fix inside plain-code limits.",
    description:
      "When a single clear incident passes every configured limit, trial-on-copy, and dry run, Exhibit deploys once. Any doubt, failure, or human edit hands control back immediately.",
    module: "autopilot_policy.py",
    status: "Practice only",
    accent: "dark",
  },
  {
    id: "linking",
    tag: "Shared root cause",
    title: "Linked incidents, one fix at a time.",
    description:
      "Detects overlapping alerts tied to the same rollout and failing request. Reviewers can confirm or unlink with a reason, and only one active fix may run across linked cases.",
    module: "linking.py",
    status: "Built",
  },
  {
    id: "workflows",
    tag: "V2 Workflows",
    title: "Track any multi-step transaction.",
    description:
      "Import ordered workflow steps from YAML — checkout, subscriptions, or bookings — and ingest idempotent step events. Timeouts stay uncertain so nothing double-charges or double-ships.",
    module: "backend/app/v2/",
    status: "Built",
    span: "wide",
  },
  {
    id: "watch",
    tag: "Recovery watch & gap",
    title: "Verify the service and the customer.",
    description:
      "Polls affected services every 15 seconds for five minutes post-fix and measures the exact Business Recovery Gap until the final impacted transaction is confirmed.",
    module: "watch.py · recovery_api.py",
    status: "Practice only",
  },
];

export const AUTOPILOT_STAGES = [
  { step: "01", title: "Alert fires", detail: "Authenticated Alertmanager intake" },
  { step: "02", title: "AI investigates", detail: "Gemini or OpenAI · read-only tools" },
  { step: "03", title: "Limits judged", detail: "Plain-code policy & proof checks" },
  { step: "04", title: "Trial & dry run", detail: "Tested on a copy, then K8s dry-run" },
  { step: "05", title: "Deploy once", detail: "Rollback, restart, scale or memory" },
  { step: "06", title: "5-min watch", detail: "Polls every 15s for regression" },
] as const;

export const AUTOPILOT_PILLARS = [
  {
    title: "AI has zero execution authority",
    body: "The model can only request redacted read-only telemetry. Remediation commands are rebuilt from validated fields by the command gate.",
  },
  {
    title: "Instant human takeover",
    body: "A missing signal, conflicting rollout, reviewer decision, or backend restart immediately pauses automation and routes the case to a person.",
  },
  {
    title: "Honest maturity labels",
    body: "Core investigation, proof linking, incident linking, and V2 workflow tracking are built today. Autopilot execution and recovery watch remain scoped to lab practice.",
  },
] as const;

export const ARCHITECTURE_FLOW = [
  { title: "Your cluster", detail: "Metrics, logs, traces & events" },
  { title: "Read-only connector", detail: "Outbound HTTPS · no inbound ports" },
  { title: "Redaction & allowlist", detail: "Strips secrets & PII before export" },
  { title: "Evidence engine", detail: "Fault DNA & cited AI findings" },
  { title: "Limits & approval", detail: "Dry-run, then policy or human" },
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
      "Choose Gemini or OpenAI per investigation request",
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
  "models": ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gpt-4.1-mini"]
}`,
  },
  {
    id: "workflows",
    number: "04",
    title: "Map business workflows",
    summary:
      "Model ordered transaction steps in a versioned YAML file and send authenticated events with opaque evidence references. Exclude credentials, payment details, and customer PII.",
    duration: "~5 min",
    guarantee: "Idempotent event ingestion — conflicting replays return HTTP 409",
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
      "Replay a synthetic fault, inspect the correlated timeline and Fault DNA matrix, and run Shadow Mode with zero production writes. Enable controlled autopilot only when your team trusts the evidence.",
    duration: "14-day pilot",
    guarantee: "0 production writes until policy limits or approval are enabled",
    fileLabel: "CLI · local rehearsal",
    highlights: [
      "Test offline with zero API keys using ./demo.sh",
      "Compare Exhibit vs raw-log baseline on the simulator",
      "Turn on EXHIBIT_AUTOPILOT=1 only inside strict limits",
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
      "Limited AI investigation quota (Gemini / OpenAI)",
      "Prometheus, Loki, Jaeger & K8s read-only monitoring",
      "Shadow Mode pilot (zero writes)",
      "Limited V2 workflow tracking",
      "Recovery & autopilot disabled — inspection only",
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
      "Full investigation workflows, linked incident coordination, and policy-gated recovery for teams operating live production services and multi-step checkouts.",
    featured: true,
    ctaLabel: "Request Standard access",
    ctaKind: "request",
    highlights: [
      "5 environments & up to 20 team members",
      "Higher AI quota & Gemini / OpenAI provider routing",
      "Full Fault DNA matrix & linked incident control",
      "Custom versioned V2 workflows & webhooks",
      "Policy-controlled recovery & dry-run verification",
      "Two-person approval & separation of duties",
      "Optional Enterprise SSO (OIDC)",
    ],
    footnote: "Every remediation still respects your policy limits or human approval.",
  },
  {
    id: "enterprise",
    name: "Enterprise",
    badge: "Custom contract",
    priceLabel: "Custom",
    priceDetail: "Tailored limits, region & SLA",
    description:
      "Dedicated isolation, custom recovery adapters, and deployment flexibility for regulated organizations requiring strict data residency, self-hosting, and security review.",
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
  { capability: "AI providers (Gemini / OpenAI)", basic: "Limited quota", standard: "Higher quota", enterprise: "Negotiated / BYOK" },
  { capability: "Monitoring & Shadow Mode", basic: "Included", standard: "Included", enterprise: "Included" },
  { capability: "Fault DNA & proof linking", basic: "Included", standard: "Included", enterprise: "Included" },
  { capability: "Linked root-cause incidents", basic: "View only", standard: "Full coordination", enterprise: "Full coordination" },
  { capability: "V2 multi-step workflows", basic: "Limited", standard: "Enabled", enterprise: "Enabled" },
  { capability: "Policy-controlled recovery", basic: "Disabled", standard: "Policy-controlled", enterprise: "Policy-controlled + custom" },
  { capability: "Two-person approval", basic: "No execution", standard: "Supported", enterprise: "Supported" },
  { capability: "Enterprise SSO", basic: "—", standard: "Optional", enterprise: "Included (OIDC / SAML)" },
  { capability: "Self-hosting / residency", basic: "Managed", standard: "Managed", enterprise: "Dedicated or self-hosted" },
  { capability: "Audit trail & export", basic: "Standard", standard: "Full history", enterprise: "Tamper-evident + SLA" },
];

export const FAQ_ITEMS = [
  {
    q: "Can the AI run commands directly in our production cluster?",
    a: "No. Both Gemini and OpenAI only have access to bounded, redacted read-only telemetry tools. Any change must pass through Exhibit's command gate, which rebuilds only four safe operations (rollback, restart, scale, memory limit) from validated fields after dry-run verification.",
  },
  {
    q: "What happens when evidence is missing or conflicting?",
    a: "Exhibit drops invalid citations, labels unsupported ideas as unproven, and lists exactly what telemetry is missing. If any policy check doubts the diagnosis, automation pauses immediately and hands the incident to a human reviewer.",
  },
  {
    q: "Can we switch between Gemini and OpenAI?",
    a: "Yes. You can choose the reasoning provider per investigation request and configure fallback models on timeout or quota exhaustion. The case audit record stores exactly which model produced each diagnosis.",
  },
  {
    q: "How does V2 workflow tracking handle timeouts?",
    a: "With EXHIBIT_V2=1, Exhibit tracks any ordered workflow from a YAML definition via authenticated POST /api/v2/events calls. Duplicate replays are deduplicated, conflicting payloads return HTTP 409, and timeouts stay marked uncertain so operators reconcile before retrying.",
  },
  {
    q: "Is billing active during the pilot?",
    a: "No payment processing runs during the pilot. Plan limits are indicative and validated during onboarding. You can also explore the entire flow offline today with ./demo.sh — no cloud cluster or API key required.",
  },
] as const;

export const TEAM = [
  "Adarsh Kumar",
  "Arnav Paniya",
  "Adithya S P",
  "Deepak Kumar",
] as const;
