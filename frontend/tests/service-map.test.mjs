import assert from "node:assert/strict";
import test from "node:test";
import { connectedEdges, mapEdges, parseServiceManifest } from "../src/lib/live/service-map.ts";
import { layoutServices } from "../src/lib/live/cases.ts";
import { dependents } from "../src/lib/live/services.ts";

const services = [
  { id: "storefront", kind: "Frontend", provider: "Vercel", calls: ["api"] },
  { id: "admin", kind: "Frontend", provider: "Vercel", calls: ["api"] },
  { id: "api", kind: "Backend", provider: "Render", calls: ["razorpay", "firebase", "db", "inventory"] },
  { id: "razorpay", kind: "Payments", provider: "Razorpay" },
  { id: "firebase", kind: "Authentication", provider: "Firebase" },
  { id: "db", kind: "Database", provider: "PostgreSQL" },
  { id: "inventory", kind: "Microservice", calls: ["cache"] },
  { id: "cache", kind: "Cache", provider: "Redis" },
];
const parse = (entries) => parseServiceManifest(JSON.stringify({ environment: "staging", services: entries }));

test("two frontends share the backend and retain their indirect dependencies", () => {
  const map = parse(services);
  const edges = mapEdges([], map);
  const nodes = layoutServices(services.map(({ id }) => id), edges);
  const x = Object.fromEntries(nodes.map(({ name, x }) => [name, x]));
  assert.equal(x.admin, x.storefront);
  assert.ok(x.storefront < x.api && x.api < x.razorpay && x.inventory < x.cache);
  assert.deepEqual(dependents(edges, "firebase"), ["admin", "api", "storefront"]);
  assert.equal(connectedEdges(edges, ["cache"]).length, edges.length);
  assert.equal(edges.length, 7);
});

test("declared and observed calls merge once, without inferring connections from providers", () => {
  const observed = [{ caller: "admin", callee: "api" }, { caller: "api", callee: "worker" }];
  const edges = mapEdges([...observed, ...observed], parse(services));
  assert.equal(edges.length, 8);
  assert.equal(edges.find((edge) => edge.caller === "admin").origin, "both");
  assert.equal(edges.find((edge) => edge.callee === "worker").origin, "observed");
  assert.equal(edges.find((edge) => edge.callee === "firebase").origin, "declared");
  assert.ok(!edges.some((edge) => edge.caller === "admin" && edge.callee === "storefront"));
  assert.equal(connectedEdges([...edges, { caller: "a", callee: "b" }], ["api"]).length, 8);
});

test("invalid source references and ambiguous dependency declarations are rejected", () => {
  assert.throws(() => parse([{ id: "api", calls: ["missing"] }]), /invalid dependency/);
  assert.throws(() => parse([{ id: "api" }, { id: "api" }]), /Duplicate/);
  assert.throws(() => parse([{ id: "api", calls: ["api"] }]), /invalid dependency/);
  assert.throws(() => parse([{ id: "api", repository: "owner/repo", revision: "main" }]), /commit SHA/);
  assert.throws(() => parseServiceManifest("not a map"), /JSON/);
});
