// Capture one loopback HTTP rejection using two reviewed files, without loading the shop's environment.
const { execFileSync } = require("node:child_process");
const { createHash } = require("node:crypto");
const { createRequire } = require("node:module");
const { resolve } = require("node:path");
const { once } = require("node:events");
const assert = require("node:assert/strict");
const commit = "99544ee2de40da0eb73cdc492e0bb562b684d481";
const repo = resolve(process.argv[2]);
const deps = createRequire(resolve(process.argv[3], "package.json"));
const express = deps("express");
const denied = () => { throw new Error("Unexpected checkout dependency"); };

function read(name, hash, imports) {
  const bytes = execFileSync("git", ["-C", repo, "show", commit + ":backend/" + name]);
  assert.equal(createHash("sha1").update("blob " + bytes.length + "\0").update(bytes).digest("hex"), hash);
  const mod = { exports: {} };
  const localRequire = key => Object.hasOwn(imports, key) ? imports[key] : denied();
  new Function("require", "module", "exports", bytes.toString())(localRequire, mod, mod.exports);
  return mod.exports;
}

async function capture() {
  const schema = read("schemas/checkout.js", "df5f2ea5959bedba14d221b36e791b027928d0b7", {zod: deps("zod")});
  const block = new Proxy({}, { get: denied });
  const router = read("routes/orders.js", "a1912c58c4e4eaf4a227b321ec701fbe98fbbe13", {
    express, "node:crypto": require("node:crypto"), "../schemas/checkout": schema,
    "../middleware/customerAuth": (_req, _res, next) => next(), "../middleware/auth": denied,
    "../store": block, "../services/razorpayService": block,
    "../security/permissions": {requirePermission: () => denied, requirePermissionIfAdmin: () => denied},
    "../schemas/paymentVerification": {}, "../security/storedUrl": {}, "../security/orderDtos": {}
  });
  const app = express();
  let observed;
  app.use(express.json(), (req, res, next) => {
    const start = performance.now();
    const present = req.get("Idempotency-Key") !== undefined;
    res.on("finish", () => {
      observed = {method: req.method, route: req.originalUrl.slice("/api/orders".length),
        status: res.statusCode, header_present: present,
        duration_ms: +(performance.now() - start).toFixed(3)};
    });
    next();
  });
  app.use("/api/orders", router);
  const server = app.listen(0, "127.0.0.1");
  try {
    await once(server, "listening");
    const body = {items: [{productId:"lab-card", quantity:1}], address: {
      name:"Lab", phone:"0000000000", line1:"Lab", city:"Lab", state:"Lab", pincode:"560001"}};
    assert(schema.checkoutSchema.safeParse(body).success);
    const recorded_at = new Date().toISOString();
    const response = await fetch("http://127.0.0.1:" + server.address().port + "/api/orders/checkout", {
      method:"POST", headers: {"content-type":"application/json"}, body:JSON.stringify(body), redirect:"error"
    });
    const {code} = await response.json();
    assert.equal(observed.status, 400);
    assert.equal(observed.header_present, false);
    assert.equal(code, "IDEMPOTENCY_KEY_REQUIRED");
    console.log(JSON.stringify({ service:"customworks-header-lab", commit, recorded_at, seconds:60,
      requests:[{...observed, offset_ms:0, code}] }, null, 2));
  } finally { server.close(); }
}
capture().catch(err => { console.error(err); process.exitCode = 1; });
