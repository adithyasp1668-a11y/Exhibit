// Run against a local V2 frontend with Playwright and Chromium already installed.
// The browser serves every API response from fixtures and uses a fresh profile.
import assert from "node:assert/strict";
import test from "node:test";
import { createRequire } from "node:module";
import sample from "../../public/sample-data.json" with { type: "json" };

const { chromium } = createRequire(import.meta.url)("playwright");

test("incident Git drafts survive navigation and reload; deployment requires a separate approval", async () => {
  const origin = new URL(process.env.EXHIBIT_TEST_URL);
  assert.ok(["localhost", "127.0.0.1"].includes(origin.hostname));
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH });
  try {
    const context = await browser.newContext({ serviceWorkers: "block" });
    await context.addInitScript(() => localStorage.setItem("exhibit-live", "1"));
    const cases = structuredClone(sample["/api/incidents"]);
    const incident = cases.find((item) => item.code_fix?.status === "working");
    const other = cases.find((item) => item.service === incident.service && item.status === "diagnosed");
    other.inconclusive = true;
    other.initial_suggestion = other.proposed_action.description;
    other.proposed_action = null;
    // Replay the existing sample change at its independent approval step.
    incident.code_fix.status = "checked";
    const approval = `/api/incidents/${incident.id}/code-fix/${incident.code_fix.id}/approve`;
    const writes = [];
    await context.route("**/*", async (route) => {
      const url = new URL(route.request().url());
      if (url.origin !== origin.origin) return route.abort();
      if (!url.pathname.startsWith("/api/")) return route.continue();
      const path = url.pathname;
      if (route.request().method() !== "GET") {
        writes.push(path);
        if (path !== approval) return route.abort();
        incident.code_fix.status = "open";
        return route.fulfill({ json: incident.code_fix });
      }
      const record = cases.find((item) => path === "/api/incidents/" + item.id);
      const data = record ?? (path === "/api/incidents" ? cases : sample[path]);
      return route.fulfill({ status: data === undefined ? 404 : 200, json: data ?? {} });
    });
    const page = await context.newPage();
    const visit = (item) => page.goto(new URL("/incidents/" + item.id, origin).href);
    const tab = (name) => page.getByRole("button", { name, exact: true }).click();
    const repo = page.getByLabel("GitHub repository");
    const sha = page.getByLabel("Commit SHA");
    await visit(incident);
    await tab("Git");
    await repo.waitFor();
    assert.equal(await repo.inputValue(), sample["/api/config"].repositories[incident.service]);
    assert.equal(await sha.inputValue(), "");
    await repo.fill("team/explicit");
    await sha.fill("a".repeat(40));
    await tab("Summary");
    await tab("Git");
    assert.equal(await repo.inputValue(), "team/explicit");
    assert.equal(await sha.inputValue(), "a".repeat(40));
    await visit(other);
    await page.getByText("Initial suggestion for review", { exact: true }).waitFor();
    await page.getByText(other.initial_suggestion, { exact: true }).first().waitFor();
    await tab("Git");
    assert.equal(await repo.inputValue(), sample["/api/config"].repositories[other.service]);
    assert.equal(await sha.inputValue(), "");
    await repo.fill("");
    await tab("Summary");
    await tab("Git");
    assert.equal(await repo.inputValue(), "");
    await page.getByText("Deployment on hold. A cited diagnosis is required.", { exact: true }).waitFor();
    await tab("Deploy change");
    await page.getByText("Before a pull request can open", { exact: true }).waitFor();
    assert.equal(await page.getByRole("button", { name: "Approve and open pull request" }).count(), 0);
    await tab("Review incident evidence");
    assert.equal(await page.getByRole("button", { name: "Evidence", exact: true }).getAttribute("aria-pressed"), "true");
    assert.deepEqual(writes, []);
    await visit(incident);
    await page.reload();
    await tab("Git");
    assert.equal(await repo.inputValue(), "team/explicit");
    assert.equal(await sha.inputValue(), "a".repeat(40));
    await tab("Deploy change");
    assert.deepEqual(writes, []);
    await tab("Approve and open pull request");
    await page.getByText("Pull request open", { exact: true }).waitFor();
    assert.deepEqual(writes, [approval]);
  } finally {
    await browser.close();
  }
});
