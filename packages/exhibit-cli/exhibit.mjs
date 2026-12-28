#!/usr/bin/env node

import { readFile, writeFile } from "node:fs/promises";
import { createInterface } from "node:readline/promises";
import { Writable } from "node:stream";
import { parseArgs, styleText } from "node:util";

const defaultIntake = "https://exhibit-duaj.onrender.com";
const configPath = "exhibit.json";
const servicePattern = /^[a-z][a-z0-9_-]{0,63}$/;
function ink(format, text, stream = process.stdout) {
  if (!stream.isTTY || "NO_COLOR" in process.env || process.env.TERM === "dumb") {
    return text;
  }
  return styleText(format, text, { stream });
}

function showHelp() {
  console.log(`${ink(["bold", "yellow"], "EXHIBIT")}  Telemetry CLI

${ink("bold", "SETUP")}
  exhibit
    Start guided setup in an interactive terminal.
  exhibit init --service <service-slug> [--url <backend-origin>]
    Create exhibit.json in your project.
  exhibit connect
    Verify intake by sending a test snapshot with empty metrics.

${ink("bold", "DIAGNOSTICS")}
  exhibit doctor [--send]
    Check local settings. Add --send to verify intake.

${ink("bold", "TELEMETRY")}
  exhibit snapshot --rps <number> --error-percent <number> --p95-ms <number>
    Send one measured service snapshot.

Run from your project root with EXHIBIT_API_KEY set in the environment.`);
}

function report(title, config, details) {
  console.log(ink(["bold", "green"], title));
  for (const [label, value] of [
    ["Service", config.service],
    ["Destination", config.url === defaultIntake ? "Exhibit" : config.url],
    ...details,
  ]) {
    console.log(`  ${ink("dim", label.padEnd(13))} ${value}`);
  }
}

function configFrom(url = defaultIntake, service) {
  const invalidUrl = "Use an HTTPS backend origin, or HTTP on localhost for testing.";
  let origin;
  try {
    origin = new URL(url);
  } catch {
    throw new Error(invalidUrl);
  }
  const loopback = ["localhost", "127.0.0.1", "[::1]"].includes(origin.hostname);
  if (
    (origin.protocol !== "https:" && !(loopback && origin.protocol === "http:")) ||
    origin.username || origin.password || origin.pathname !== "/" || origin.search || origin.hash
  ) {
    throw new Error(invalidUrl);
  }
  if (typeof service !== "string" || !servicePattern.test(service)) {
    throw new Error("Use a lowercase service slug such as checkout-api.");
  }
  return { url: origin.origin, service };
}

async function loadConfig({ optional = false } = {}) {
  let data;
  try {
    data = JSON.parse(await readFile(configPath, "utf8"));
  } catch (error) {
    if (error.code === "ENOENT") {
      if (optional) return null;
      throw new Error("Run exhibit from this project directory to set up the connection.");
    }
    throw new Error("Could not read exhibit.json as JSON.");
  }
  return configFrom(data?.url, data?.service);
}

function workspaceKey(value) {
  const key = value?.trim();
  if (!key || !/^exh_[A-Za-z0-9_-]+$/.test(key)) {
    throw new Error("Use an Exhibit workspace API key beginning with exh_.");
  }
  return key;
}

function metric(value, flag, max = Infinity) {
  const number = Number(value);
  if (!value?.trim() || !Number.isFinite(number) || number < 0 || number > max) {
    const range = max === Infinity ? "a finite, non-negative number" : `a number between 0 and ${max}`;
    throw new Error(`--${flag} must be ${range}.`);
  }
  return number;
}

async function sendSnapshot(config, key, metrics) {
  let response;
  try {
    response = await fetch(`${config.url}/api/v2/service-snapshots`, {
      method: "POST",
      redirect: "error",
      signal: AbortSignal.timeout(10_000),
      headers: { Authorization: `Bearer ${key}`, "Content-Type": "application/json" },
      body: JSON.stringify({
        sampled_at: new Date().toISOString(),
        services: [{ service: config.service, ...metrics }],
      }),
    });
  } catch {
    throw new Error("Could not reach the backend intake. Check the URL, TLS, and connectivity.");
  }

  if (response.status === 401 || response.status === 403) {
    throw new Error(`Exhibit rejected the workspace key (HTTP ${response.status}). Check the key and its status.`);
  }
  if (response.status === 404) {
    throw new Error("Telemetry endpoint returned HTTP 404. Check the backend URL and that Exhibit V2 is enabled.");
  }
  if (response.status !== 202) {
    throw new Error(`Exhibit did not accept the snapshot (HTTP ${response.status}).`);
  }
  const receipt = await response.json().catch(() => null);
  if (receipt?.stored !== true) {
    throw new Error("Exhibit accepted the request but did not store a new snapshot.");
  }
}

const testMetrics = {
  requests_per_second: null,
  error_percent: null,
  p95_ms: null,
};

async function saveConfig(config) {
  try {
    await writeFile(configPath, JSON.stringify(config.url === defaultIntake ? { service: config.service } : config, null, 2) + "\n", { flag: "wx" });
    return true;
  } catch (error) {
    if (error.code !== "EEXIST") throw new Error("Could not write exhibit.json.");
    const previous = await loadConfig();
    if (previous.url !== config.url || previous.service !== config.service) {
      throw new Error("exhibit.json already exists. Edit it to change the backend or service.");
    }
    return false;
  }
}

async function projectService() {
  let name;
  try {
    name = JSON.parse(await readFile("package.json", "utf8"))?.name;
  } catch (error) {
    if (error.code !== "ENOENT" && !(error instanceof SyntaxError)) {
      throw new Error("Could not read package.json.");
    }
  }
  const project = typeof name === "string" && name.trim()
    ? name.split("/").pop()
    : process.cwd().split(/[\\/]/).pop();
  const slug = project.toLowerCase().replace(/[^a-z0-9_-]+/g, "-").replace(/^-+|-+$/g, "");
  return (slug && /^[a-z]/.test(slug) ? slug : "service-" + slug).slice(0, 64);
}

async function guidedSetup() {
  const configOnDisk = await loadConfig({ optional: true });
  let hideInput = false;
  const output = new Writable({
    write(chunk, encoding, done) {
      if (hideInput) done();
      else process.stdout.write(chunk, encoding, done);
    },
  });
  const terminal = createInterface({ input: process.stdin, output, terminal: true });
  const cancelled = new AbortController();
  terminal.on("SIGINT", () => cancelled.abort());
  const ask = (prompt) => terminal.question(prompt, { signal: cancelled.signal });

  try {
    console.log(`\n${ink(["bold", "yellow"], "EXHIBIT")}  Connect your project\n`);
    const config = configOnDisk ?? configFrom(defaultIntake, await projectService());
    console.log(`   Service  ${config.service}`);
    console.log("   Get a key from https://exhibit-smoky.vercel.app/integrations");
    if (config.url !== defaultIntake) {
      const answer = await ask(`   Send your key to ${config.url}? [y/N] `);
      if (answer.trim().toLowerCase() !== "y") throw new Error("Setup cancelled.");
    }

    process.stdout.write("   Paste your workspace API key (hidden): ");
    hideInput = true;
    let key;
    try {
      key = workspaceKey(await ask(""));
    } finally {
      hideInput = false;
      process.stdout.write("\n");
    }

    console.log(`\n${ink("bold", "Verify connection")}`);
    await sendSnapshot(config, key, testMetrics);
    await saveConfig(config);
    report("Connected to Exhibit", config, [
      ["Intake", "Test snapshot stored · HTTP 202"],
      ["Config file", configPath],
      ["Next", "Set EXHIBIT_API_KEY in your monitoring worker to send metrics later."],
    ]);
  } catch (error) {
    if (!cancelled.signal.aborted) throw error;
    console.log("\nSetup cancelled.");
    process.exitCode = 130;
  } finally {
    terminal.close();
  }
}

async function main() {
  const [command, ...args] = process.argv.slice(2);
  if (!command && process.stdin.isTTY && process.stdout.isTTY) {
    await guidedSetup();
    return;
  }
  if (!command || command === "--help" || command === "help") {
    showHelp();
    return;
  }
  const options = {
    init: { url: { type: "string" }, service: { type: "string" } },
    connect: {},
    doctor: { send: { type: "boolean" } },
    snapshot: {
      rps: { type: "string" },
      "error-percent": { type: "string" },
      "p95-ms": { type: "string" },
    },
  };
  if (!Object.hasOwn(options, command)) throw new Error("Unknown command. Run exhibit --help.");
  if (args.length === 1 && args[0] === "--help") {
    showHelp();
    return;
  }
  let values;
  try {
    ({ values } = parseArgs({ args, options: options[command] }));
  } catch {
    throw new Error("Invalid arguments. Run exhibit --help for the supported flags.");
  }

  if (command === "init") {
    const config = configFrom(values.url, values.service);
    if (!(await saveConfig(config))) {
      report("Configuration already up to date", config, [["Config file", configPath]]);
      return;
    }
    report("Configuration created", config, [
      ["Config file", configPath],
      ["Next", "Set EXHIBIT_API_KEY, then run exhibit connect."],
    ]);
    return;
  }

  const config = await loadConfig();
  const key = workspaceKey(process.env.EXHIBIT_API_KEY);
  if (command === "doctor" && !values.send) {
    report("Local configuration valid", config, [
      ["API key", "Present in environment"],
      ["Next", "Run exhibit doctor --send to verify intake."],
    ]);
    return;
  }

  const metrics = command === "snapshot" ? {
    requests_per_second: metric(values.rps, "rps"),
    error_percent: metric(values["error-percent"], "error-percent", 100),
    p95_ms: metric(values["p95-ms"], "p95-ms"),
  } : testMetrics;
  await sendSnapshot(config, key, metrics);
  const details = [["Intake", "Stored · HTTP 202"]];
  if (command === "snapshot") {
    details.push(
      ["Request rate", `${metrics.requests_per_second} req/s`],
      ["Error rate", `${metrics.error_percent}%`],
      ["p95 latency", `${metrics.p95_ms} ms`],
    );
  }
  report(command === "snapshot" ? "Service snapshot sent" : "Test snapshot sent", config, details);
}

main().catch((error) => {
  console.error(`${ink(["bold", "red"], "Exhibit error", process.stderr)}  ${error.message}`);
  process.exitCode = 1;
});
