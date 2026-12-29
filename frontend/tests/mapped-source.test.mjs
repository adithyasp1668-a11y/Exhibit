import assert from "node:assert/strict";
import test from "node:test";
import {sourceRef, readMappedSource} from "../src/lib/live/mapped-source.ts";

const repo = "team/Shop", revision = "1".repeat(40);
const row = {id:"git-123",label:"backend",repository:repo,revision};
const ref = {repository:repo,revision,label:row.label};

test("scanned label or id must match exactly and belong to this connected workspace", () => {
  assert.deepEqual(sourceRef("backend",[row],[repo]),ref);
  assert.deepEqual(sourceRef(row.id,[row],[repo]),ref);
  assert.equal(sourceRef("back",[row],[repo]),undefined);
  assert.equal(sourceRef("backend",[row],[]),undefined);
  assert.equal(sourceRef("backend",[row],[repo],"other/shop"),undefined);
  assert.equal(sourceRef("backend",[row,{...row,id:"git-456"}],[repo]),undefined);
  assert.equal(sourceRef("backend",[{...row,revision:"main"}],[repo]),undefined);
});

test("read pinned source only, mask sensitive lines and never send incident text", async t => {
  const paths = [];
  t.mock.method(globalThis,"fetch",async (url, options) => {
    assert.equal(options.credentials,"omit");
    assert.equal(options.referrerPolicy,"no-referrer");
    assert.equal(options.redirect,"error");
    const base = "https://raw.githubusercontent.com/team/Shop/"+revision+"/backend/";
    assert.ok(url.startsWith(base));
    paths.push(url.slice(base.length));
    if (url.endsWith("package.json")) return Response.json({main:"server.js"});
    if (url.endsWith("server.js")) return new Response("require('./orders'); require('./../other'); require('./.env');");
    return new Response("const apiKey = 'example';\nfunction orders() {}");
  });
  const data = await readMappedSource(ref,"private report about orders");
  assert.deepEqual(paths,["package.json","server.js","orders.js"]);
  assert.equal(data.files,2);
  assert.equal(data.passages[0].path,"backend/orders.js");
  assert.ok(!JSON.stringify(data).includes("example"));
});

test("unavailable source never produces invented excerpts", async t => {
  t.mock.method(globalThis,"fetch", async () => new Response("",{status:404}));
  await assert.rejects(readMappedSource(ref,"checkout"),/No readable public source/);
});
