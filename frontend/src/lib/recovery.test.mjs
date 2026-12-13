import test from "node:test";
import assert from "node:assert/strict";
import { watchCase } from "./recovery.mjs";

function fixture(read) {
  const sockets = [], snapshots = [], events = [], states = [], timers = new Set();
  const watcher = watchCase({
    id: "a", read,
    subscribe(id, send, drop) {
      const socket = { id, send, drop };
      sockets.push(socket);
      return () => { socket.closed = true; };
    },
    activity: e => events.push(e), snapshot: data => snapshots.push(data),
    connection: (...state) => states.push(state),
    schedule(fn, ms) { const task = { fn, ms }; timers.add(task); return task; },
    cancel: task => timers.delete(task),
  });
  watcher.follow();
  return { watcher, sockets, events, states, snapshots, timers, tick: () => [...timers][0].fn() };
}

test("dropped stream reads saved progress and reattaches once, stale callbacks ignored", async () => {
  const f = fixture(async id => ({ id, status: "investigating" }));
  f.sockets[0].drop();
  await f.tick();
  assert.equal(f.sockets.length, 2);
  assert.ok(f.sockets[0].closed);
  f.sockets[0].send({ type: "complete" });
  f.sockets[1].send({ type: "attempt" });
  assert.equal(f.events.length, 1);
  assert.equal(f.snapshots.length, 1);
});

test("silent stream checks for completion and stops", async () => {
  const f = fixture(async id => ({ id, status: "diagnosed" }));
  assert.equal([...f.timers][0].ms, 45000);
  await f.tick();
  assert.equal(f.snapshots[0].status, "diagnosed");
  assert.equal(f.timers.size, 0);
});

test("failure reads partial evidence without a new investigation", async () => {
  const f = fixture(async id => ({ id, status: "failed", tool_log: [{ exhibits: ["MET-1"] }] }));
  f.sockets[0].send({ type: "error" });
  await Promise.resolve();
  assert.deepEqual(f.snapshots[0].tool_log[0].exhibits, ["MET-1"]);
  assert.equal(f.sockets.length, 1);
  assert.deepEqual(f.states.at(-1), [false, null]);
});

test("bounded retries, wrong case rejected, manual read resumes", async () => {
  let online = false;
  const f = fixture(async id => ({ id: online ? id : "other", status: "diagnosed" }));
  f.sockets[0].drop();
  for (const ms of [1000, 2000, 4000]) {
    assert.equal([...f.timers][0].ms, ms);
    await f.tick();
  }
  assert.equal(f.timers.size, 0);
  assert.equal(f.snapshots.length, 0);
  online = true;
  await f.watcher.check();
  assert.equal(f.snapshots.length, 1);
});

test("navigation cancels pending reads and timers", async () => {
  let resolve;
  const f = fixture(() => new Promise(done => { resolve = done; }));
  const pending = f.watcher.check();
  f.watcher.stop();
  resolve({ id: "a", status: "investigating" });
  await pending;
  assert.equal(f.snapshots.length, 0);
  assert.equal(f.timers.size, 0);
  assert.equal(f.sockets.length, 1);
});
