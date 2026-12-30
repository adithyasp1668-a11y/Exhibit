import assert from "node:assert/strict";
import test from "node:test";
import { requestProblems, requestText } from "../src/lib/access-request.ts";

const good = { name: "Asha", email: "asha@shop.example", company: "Shop", business: "Online shops", plan: "Basic" };

test("a complete request has no problems and lists every answer", () => {
  assert.deepEqual(requestProblems(good), {});
  const text = requestText({ ...good, name: "  Asha " });
  for (const part of ["Name: Asha\n", "asha@shop.example", "Company: Shop", "Online shops", "Plan: Basic"]) assert.ok(text.includes(part), part);
});

test("missing and mistyped answers are named", () => {
  assert.deepEqual(Object.keys(requestProblems({ ...good, name: " ", email: "", company: "" })), ["name", "email", "company"]);
  for (const email of ["asha", "asha@shop", "a b@shop.example", "@shop.example"]) assert.ok(requestProblems({ ...good, email }).email, email);
});
