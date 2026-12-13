// Builds a believable investigation for any alert in mock mode, so a new alert
// gets evidence about its own service instead of reusing another case's exhibits.

const PORTS = {
  frontend: 8080,
  cartservice: 7070,
  productcatalogservice: 3550,
  currencyservice: 7000,
  paymentservice: 50051,
  shippingservice: 50051,
  emailservice: 8080,
  checkoutservice: 5050,
  recommendationservice: 8080,
  adservice: 9555,
  "redis-cart": 6379,
};

const DOWNSTREAM = {
  frontend: ["productcatalogservice", "cartservice", "currencyservice", "recommendationservice", "adservice"],
  checkoutservice: ["paymentservice", "shippingservice", "emailservice", "currencyservice"],
  cartservice: ["redis-cart"],
};

const RPC = {
  productcatalogservice: "hipstershop.ProductCatalogService/GetProduct",
  cartservice: "hipstershop.CartService/GetCart",
  currencyservice: "hipstershop.CurrencyService/Convert",
  recommendationservice: "hipstershop.RecommendationService/ListRecommendations",
  adservice: "hipstershop.AdService/GetAds",
  paymentservice: "hipstershop.PaymentService/Charge",
  shippingservice: "hipstershop.ShippingService/GetQuote",
  emailservice: "hipstershop.EmailService/SendOrderConfirmation",
  checkoutservice: "hipstershop.CheckoutService/PlaceOrder",
  "redis-cart": "redis HGETALL",
  frontend: "HTTP GET /",
};

function hash(str) {
  let h = 2166136261;
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

function rng(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const pad = (n) => String(n).padStart(2, "0");
function clock(ms) {
  const d = new Date(ms);
  return `${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}`;
}
function clockSec(ms) {
  const d = new Date(ms);
  return `${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}:${pad(d.getUTCSeconds())}Z`;
}

export function inferCauseType(metric = "", seed = 0) {
  const m = metric.toLowerCase();
  if (/mem|oom/.test(m)) return "oom";
  if (/restart|crash|kill/.test(m)) return "pod_crash";
  if (/err|5xx|fail|unavail/.test(m)) return seed % 2 ? "bad_config" : "pod_crash";
  return "latency";
}

function series({ r, startMs, points, base, jitter, anomalyFrom, peak, decimals = 0 }) {
  const out = [];
  for (let i = 0; i < points; i++) {
    const t = startMs + i * 60_000;
    const anomalous = i >= anomalyFrom;
    let v = base + (r() - 0.5) * 2 * jitter;
    if (anomalous) v = peak * (0.92 + r() * 0.08);
    const f = 10 ** decimals;
    out.push({ time: clock(t), value: Math.max(0, Math.round(v * f) / f), ...(anomalous ? { anomaly: true } : {}) });
  }
  return out;
}

/**
 * @param incident  the incident being investigated
 * @param nextId    (prefix) => new unique exhibit id, e.g. "MET-101"
 */
export function generateInvestigation(incident, nextId) {
  const seed = hash(`${incident.id}:${incident.service}:${incident.metric}`);
  const r = rng(seed);
  const svc = incident.service;
  const type = inferCauseType(incident.metric, seed);
  const candidates = DOWNSTREAM[svc];
  const culprit = candidates ? candidates[seed % candidates.length] : svc;
  // The service that observes the failure: the alerted service, or frontend when
  // the alert is on the culprit itself.
  const caller = culprit === svc ? "frontend" : svc;
  const fire = Date.parse(incident.firing_time) || Date.now();
  const onset = fire - 60_000;
  const start = fire - 9 * 60_000;
  const ns = "default";
  const exhibits = {};
  const steps = [];
  const add = (ex) => {
    exhibits[ex.id] = ex;
    return ex.id;
  };
  const step = (tool, args, summary, exIds = [], duration_ms = 120 + Math.round(r() * 200)) => {
    const edges = tool === "get_service_graph"
      ? (candidates ? candidates.map(callee => ({ caller: svc, callee })) : [{ caller, callee: svc }])
      : tool === "get_traces"
        ? exhibits[exIds[0]].spans.slice(1).map(span => ({ caller, callee: span.service }))
        : [];
    steps.push({ step: steps.length + 1, tool, args, duration_ms, summary, exhibits: exIds, edges });
  };

  step(
    "get_service_graph",
    {},
    candidates
      ? `${svc} calls ${candidates.join(", ")}. Checking each dependency.`
      : `${svc} has ${caller === svc ? "no upstream callers in scope" : `${caller} as its main caller`}.`,
    [],
    100 + Math.round(r() * 80)
  );

  let causes;
  let unknowns;
  let action;
  let firstSignal;

  if (type === "latency") {
    const base = 30 + Math.round(r() * 20);
    const peak = 600 + Math.round(r() * 300);
    const met = add({
      id: nextId("MET"),
      type: "metric",
      title: `${culprit} p95 request latency`,
      service: culprit,
      unit: "ms",
      baseline: `${base}ms`,
      anomaly_peak: `${peak}ms`,
      threshold: 250,
      anomaly_window: { start: clock(onset), end: clock(fire + 120_000) },
      series: series({ r, startMs: start, points: 12, base, jitter: 5, anomalyFrom: 8, peak }),
    });
    const total = peak + 40 + Math.round(r() * 30);
    const share = Math.round((peak / total) * 1000) / 10;
    const trace = add({
      id: nextId("TRACE"),
      type: "trace",
      title: `${RPC[caller] || "HTTP GET /"} critical path`,
      trace_id: seed.toString(16).padStart(8, "0") + "a3ce929d0e0e4736",
      total_duration_ms: total,
      spans: [
        { span_id: "sp-1", service: caller, operation: RPC[caller] || "HTTP GET /", start_ms: 0, duration_ms: total, status: "slow" },
        { span_id: "sp-2", service: culprit, operation: RPC[culprit], start_ms: 18, duration_ms: peak, status: "slow", note: `${share}% of total trace time` },
        { span_id: "sp-3", service: "currencyservice" === culprit ? "productcatalogservice" : "currencyservice", operation: "dependency call", start_ms: peak + 24, duration_ms: 12, status: "ok" },
      ],
    });
    const log = add({
      id: nextId("LOG"),
      type: "log",
      title: `${caller} warnings calling ${culprit}`,
      service: caller,
      lines: [
        { timestamp: clockSec(onset + 11_000), level: "WARN", pod: `${caller}-6d9c7f8b4-x9k2p`, count: 20 + Math.round(r() * 60), message: `context deadline approaching calling ${culprit}:${PORTS[culprit]} (elapsed=${peak - 10}ms)` },
      ],
    });
    const evt = add({
      id: nextId("EVT"),
      type: "event",
      title: `Kubernetes events in namespace ${ns}`,
      namespace: ns,
      events: [
        { time: clockSec(start + 60_000), type: "Normal", reason: "Pulled", object: `pod/loadgenerator-5f7b-9k2l`, message: `No restarts, OOMKills or rollouts on ${culprit}` },
      ],
    });
    step("get_traces", { service: caller, start: clock(start), end: clock(fire + 300_000), limit: 10 }, `Critical path shows ${share}% of request time inside ${culprit}.`, [trace]);
    step("get_metrics", { service: culprit, metric: "p95_latency", start: clock(start), end: clock(fire + 120_000) }, `p95 rose from ${base}ms to ${peak}ms at ${clock(onset)}.`, [met]);
    step("get_logs", { service: caller, start: clock(onset), end: clock(fire + 120_000), level: "WARN" }, `${caller} warns about slow calls to ${culprit}; no application errors.`, [log]);
    step("get_k8s_events", { namespace: ns, start: clock(start), end: clock(fire + 120_000) }, "No restarts, OOMKills or rollouts in the window.", [evt]);
    firstSignal = { time: new Date(onset).toISOString(), text: `${culprit} p95 latency starts rising`, exhibits: [met] };
    causes = [
      {
        rank: 1,
        service: culprit,
        cause_type: "latency",
        summary: `Network delay on ${culprit} slows ${caller} requests`,
        confidence: 0.78 + Math.round(r() * 12) / 100,
        claims: [
          { text: `p95 latency of ${culprit} rose from ${base}ms to ${peak}ms at ${clock(onset)}`, exhibits: [met], status: "supported" },
          { text: `${share}% of ${caller} request time is spent waiting on ${culprit}`, exhibits: [trace], status: "supported" },
          { text: "No crashes or rollouts in the window, which points to network-level delay", exhibits: [evt], status: "supported" },
        ],
      },
      {
        rank: 2,
        service: culprit,
        cause_type: "cpu_saturation",
        summary: `CPU throttling on ${culprit}`,
        confidence: 0.12 + Math.round(r() * 8) / 100,
        claims: [{ text: "CPU throttling metrics were not queried", exhibits: [], status: "hypothesis" }],
      },
      {
        rank: 3,
        service: caller,
        cause_type: "downstream_cascade",
        summary: `${caller} latency is a symptom of slow ${culprit} calls`,
        confidence: 0.06 + Math.round(r() * 6) / 100,
        claims: [{ text: `${caller} logs deadline warnings on ${culprit}:${PORTS[culprit]}`, exhibits: [log], status: "supported" }],
      },
    ];
    unknowns = [`No logs explain why the delay on ${culprit} started at ${clock(onset)}`];
    action = { description: `No safe automatic action for network delay. Check for an active NetworkChaos experiment on ${culprit}.`, command: null, status: "none" };
  } else if (type === "pod_crash" || type === "oom") {
    const oom = type === "oom";
    const pod = `${culprit}-${(seed % 0xffffff).toString(16)}-k4l9p`;
    const evt = add({
      id: nextId("EVT"),
      type: "event",
      title: `${culprit} ${oom ? "OOMKilled" : "restart"} events`,
      namespace: ns,
      events: oom
        ? [
            { time: clockSec(onset), type: "Warning", reason: "OOMKilling", object: `pod/${pod}`, message: "Memory cgroup out of memory: Killed process 1 (server)" },
            { time: clockSec(onset + 6_000), type: "Warning", reason: "BackOff", object: `pod/${pod}`, message: `Back-off restarting failed container server in pod ${pod}` },
          ]
        : [
            { time: clockSec(onset), type: "Normal", reason: "Killing", object: `pod/${pod}`, message: "Stopping container server" },
            { time: clockSec(onset + 15_000), type: "Warning", reason: "Unhealthy", object: `pod/${pod}`, message: `Readiness probe failed: failed to connect service ":${PORTS[culprit]}" within 1s` },
            { time: clockSec(onset + 38_000), type: "Normal", reason: "Started", object: `pod/${pod}`, message: "Started container server (restart 1)" },
          ],
    });
    const met = oom
      ? add({
          id: nextId("MET"),
          type: "metric",
          title: `${culprit} container memory working set`,
          service: culprit,
          unit: "MB",
          baseline: "110MB",
          anomaly_peak: "256MB",
          threshold: 220,
          anomaly_window: { start: clock(onset - 120_000), end: clock(onset) },
          series: [110, 116, 128, 141, 162, 188, 214, 238, 256, 92, 118, 150].map((v, i) => ({ time: clock(start + i * 60_000), value: v, ...(i >= 7 && i <= 8 ? { anomaly: true } : {}) })),
        })
      : add({
          id: nextId("MET"),
          type: "metric",
          title: `${caller} error rate`,
          service: caller,
          unit: "%",
          baseline: "0.1%",
          anomaly_peak: `${30 + Math.round(r() * 20)}%`,
          threshold: 5,
          anomaly_window: { start: clock(onset), end: clock(onset + 120_000) },
          series: series({ r, startMs: start, points: 12, base: 0.1, jitter: 0.1, anomalyFrom: 8, peak: 30 + r() * 20, decimals: 1 }),
        });
    const log = add({
      id: nextId("LOG"),
      type: "log",
      title: `${caller} errors calling ${culprit}`,
      service: caller,
      lines: [
        { timestamp: clockSec(onset + 1_000), level: "ERROR", pod: `${caller}-6d9c7f8b4-x9k2p`, count: 60 + Math.round(r() * 90), message: `rpc error: code = Unavailable desc = connection error: dial tcp 10.96.${seed % 200}.${seed % 50}:${PORTS[culprit]}: connect: connection refused` },
      ],
    });
    step("get_k8s_events", { namespace: ns, start: clock(start), end: clock(fire + 120_000) }, oom ? `${culprit} was OOMKilled at ${clockSec(onset)} and is in BackOff.` : `${culprit} container was killed at ${clockSec(onset)} and restarted 38s later.`, [evt]);
    step("get_metrics", { service: oom ? culprit : caller, metric: oom ? "memory_working_set" : "error_rate", start: clock(start), end: clock(fire + 120_000) }, oom ? "Memory climbed from 110MB to the 256MB limit before the kill." : `${caller} error rate jumped while ${culprit} was down.`, [met]);
    step("get_logs", { service: caller, start: clock(onset), end: clock(fire + 120_000), level: "ERROR" }, `${caller} logs connection refused calling ${culprit}:${PORTS[culprit]}.`, [log]);
    firstSignal = { time: new Date(onset).toISOString(), text: oom ? `${culprit} OOMKilled` : `${culprit} container killed`, exhibits: [evt] };
    causes = [
      {
        rank: 1,
        service: culprit,
        cause_type: type,
        summary: oom ? `${culprit} ran out of memory and was OOMKilled` : `${culprit} container was killed; callers failed until it restarted`,
        confidence: 0.8 + Math.round(r() * 12) / 100,
        claims: [
          { text: oom ? `Kubernetes recorded OOMKilling on ${culprit} at ${clockSec(onset)}` : `${culprit} container was killed at ${clockSec(onset)}`, exhibits: [evt], status: "supported" },
          { text: oom ? "Working set memory climbed to the 256MB limit before the kill" : `${caller} error rate rose while ${culprit} was down`, exhibits: [met], status: "supported" },
          { text: `${caller} logged connection refused errors calling ${culprit}`, exhibits: [log], status: "supported" },
        ],
      },
      {
        rank: 2,
        service: caller,
        cause_type: "downstream_cascade",
        summary: `${caller} errors are a symptom of the ${culprit} outage`,
        confidence: 0.1 + Math.round(r() * 6) / 100,
        claims: [{ text: `${caller} errors all target ${culprit}`, exhibits: [log], status: "supported" }],
      },
      {
        rank: 3,
        service: culprit,
        cause_type: "bad_config",
        summary: `A config change on ${culprit} caused the restart`,
        confidence: 0.04,
        claims: [{ text: "No rollout history was checked", exhibits: [], status: "hypothesis" }],
      },
    ];
    unknowns = [oom ? "Which allocation drove the memory growth is not visible without profiling" : `Why the ${culprit} container was killed is not recorded in events`];
    action = oom
      ? { description: `Raise the ${culprit} memory limit from 256Mi to 512Mi`, command: `kubectl set resources deployment/${culprit} -n ${ns} --limits=memory=512Mi`, status: "pending" }
      : { description: `Restart the ${culprit} deployment to replace the failed pod`, command: `kubectl rollout restart deployment/${culprit} -n ${ns}`, status: "pending" };
  } else {
    const rev = 6 + (seed % 12);
    const key = culprit === "paymentservice" ? "PAYMENT_GATEWAY_ADDR" : `${culprit.replace(/service$/, "").toUpperCase()}_SERVICE_ADDR`;
    const before = `${culprit}:${PORTS[culprit]}`;
    const after = `${culprit}:${PORTS[culprit] + 1}`;
    const chg = add({
      id: nextId("CHG"),
      type: "change",
      title: `${culprit} Deployment revision #${rev} diff`,
      service: culprit,
      revision: rev,
      timestamp: clockSec(onset - 20_000),
      actor: "ci-deployer",
      diff: [{ key, before, after }],
    });
    const log = add({
      id: nextId("LOG"),
      type: "log",
      title: `${caller} and ${culprit} error logs`,
      service: culprit,
      lines: [
        { timestamp: clockSec(onset), level: "ERROR", pod: `${culprit}-5b8d9f4c-q7w2z`, count: 90 + Math.round(r() * 60), message: `dial tcp ${after}: connect: connection refused` },
        { timestamp: clockSec(onset + 1_000), level: "ERROR", pod: `${caller}-7d4b6c9f-p2m8x`, count: 80 + Math.round(r() * 40), message: `rpc error: code = Internal desc = ${culprit} call failed` },
      ],
    });
    const peak = 60 + Math.round(r() * 38);
    const met = add({
      id: nextId("MET"),
      type: "metric",
      title: `${culprit} error rate`,
      service: culprit,
      unit: "%",
      baseline: "0.0%",
      anomaly_peak: `${peak}%`,
      threshold: 5,
      anomaly_window: { start: clock(onset), end: clock(fire + 120_000) },
      series: series({ r, startMs: start, points: 12, base: 0, jitter: 0, anomalyFrom: 8, peak, decimals: 1 }),
    });
    step("get_logs", { service: caller, start: clock(start), end: clock(fire + 120_000), level: "ERROR" }, `${caller} fails calling ${culprit}; ${culprit} cannot reach ${after}.`, [log]);
    step("get_recent_changes", { namespace: ns, start: clock(start - 300_000), end: clock(fire + 120_000) }, `${culprit} revision #${rev} changed ${key} at ${clockSec(onset - 20_000)}.`, [chg]);
    step("get_metrics", { service: culprit, metric: "error_rate", start: clock(start), end: clock(fire + 120_000) }, `${culprit} error rate jumped from 0% to ${peak}% right after the rollout.`, [met]);
    firstSignal = { time: new Date(onset - 20_000).toISOString(), text: `${culprit} revision #${rev} rolled out`, exhibits: [chg] };
    causes = [
      {
        rank: 1,
        service: culprit,
        cause_type: "bad_config",
        summary: `Bad ${key} value introduced in ${culprit} revision #${rev}`,
        confidence: 0.86 + Math.round(r() * 8) / 100,
        claims: [
          { text: `${key} changed from ${before} to ${after} at ${clockSec(onset - 20_000)}`, exhibits: [chg], status: "supported" },
          { text: `${culprit} logs connection refused on ${after}`, exhibits: [log], status: "supported" },
          { text: `Error rate rose to ${peak}% right after the rollout`, exhibits: [met], status: "supported" },
        ],
      },
      {
        rank: 2,
        service: caller,
        cause_type: "downstream_cascade",
        summary: `${caller} failures come from ${culprit}`,
        confidence: 0.08,
        claims: [{ text: `${caller} errors wrap failed ${culprit} calls`, exhibits: [log], status: "supported" }],
      },
    ];
    unknowns = [];
    action = { description: `Roll back ${culprit} to revision #${rev - 1} to restore ${key}=${before}`, command: `kubectl rollout undo deployment/${culprit} -n ${ns} --to-revision=${rev - 1}`, status: "pending" };
  }

  const tokens = 4200 + Math.round(r() * 2800);
  return {
    exhibits,
    steps,
    causes,
    unknowns,
    firstSignal,
    proposed_action: { id: `ACT-${incident.id.split("-").pop()}`, dry_run_output: null, ...action },
    metrics: {
      time_to_diagnosis_s: Math.round((6 + r() * 6) * 10) / 10,
      tokens_total: tokens,
      cost_usd: Math.round(tokens * 0.00000031 * 10000) / 10000,
      tool_calls: steps.length,
      retries: 0,
      attempts: 1,
      max_attempts: 3,
      model: "gemini-2.5-flash",
    },
  };
}
