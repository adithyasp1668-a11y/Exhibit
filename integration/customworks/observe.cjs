// Loaded from a ConfigMap outside the application. Only observe the fixed lab route.
const { subscribe } = require("node:diagnostics_channel");
const { randomBytes } = require("node:crypto");
const path = "/api/products/public";
const id = n => randomBytes(n).toString("hex");
const ns = () => BigInt(Date.now()) * 1000000n;
const monitor = "http://telemetry.monitoring";
async function post(url, body) {
  try {
    const res = await fetch(monitor + url, {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify(body), signal: AbortSignal.timeout(2500)
    });
    if (!res.ok) console.warn("Telemetry rejected", res.status);
    await res.body?.cancel();
  } catch { console.warn("Telemetry unavailable"); }
}
function span(service, traceId, spanId, parentSpanId, start, elapsed, status) {
  const client = service === "catalog-probe";
  const end = String(start + elapsed);
  const error = status < 200 || status >= 400;
  const data = {
    traceId, spanId, parentSpanId, name: "GET " + path, kind: client ? 3 : 2,
    startTimeUnixNano: String(start), endTimeUnixNano: end,
    status: {code: error ? 2 : 1},
    attributes: [{key:"http.response.status_code", value:{intValue:String(status)}}]
  };
  void post(":4318/v1/traces", {resourceSpans:[{
    resource:{attributes:[{key:"service.name", value:{stringValue:service}}]},
    scopeSpans:[{scope:{name:"exhibit.catalog"}, spans:[data]}]
  }]});
  if (!client) void post(":3100/loki/api/v1/push", {streams:[{
    stream:{app:service, pod:process.env.HOSTNAME},
    values:[[end, (error ? "ERROR" : "INFO") + " GET " + path + " HTTP " + status +
      " " + (Number(elapsed)/1e6).toFixed(2) + "ms trace=" + traceId]]
  }]});
}

if (require.main === module) {
  async function probe() {
    const trace = id(16), parent = id(8), start = ns(), t = process.hrtime.bigint();
    let status = 0;
    try {
      const r = await fetch("http://customworks:4000" + path, {
        headers:{traceparent:"00-" + trace + "-" + parent + "-01"},
        signal:AbortSignal.timeout(4000)
      });
      status = r.status;
      const {products} = await r.json();
      if (products?.length !== 1 || products[0].id !== "cw-demo") console.warn("Unexpected catalogue");
    } catch { console.warn("Catalogue unavailable"); }
    span("catalog-probe", trace, parent, undefined, start, process.hrtime.bigint()-t, status);
  }
  setInterval(probe, 5000);
  void probe();
} else {
  subscribe("http.server.request.start", ({request, response}) => {
    if (request.method !== "GET" || request.url !== path) return;
    const match = /^00-([0-9a-f]{32})-([0-9a-f]{16})-01$/.exec(request.headers.traceparent);
    const start = ns(), t = process.hrtime.bigint();
    response.once("close", () => span("customworks", match?.[1] || id(16), id(8),
      match?.[2], start, process.hrtime.bigint()-t, response.writableFinished ? response.statusCode : 0));
  });
}
