// Records what the real CustomWorks checkout does for test shoppers: node record.js <CustomWorks backend> <seconds> <commit> > recording.json
//
// Real: the routes, the validation, the store with its SQL, every answer, timing and order number.
// Stand-ins: Postgres runs in memory (PGlite), and sign-in, Razorpay and email are replaced. No live shop, customer or payment.
// Needs @electric-sql/pglite next to this file and an installed CustomWorks backend.
const path = require('node:path'), Module = require('node:module'), http = require('node:http'), crypto = require('node:crypto');
const { PGlite } = require('@electric-sql/pglite');
const app_dir = process.argv[2];
Object.assign(process.env, { NODE_ENV: 'development', DATABASE_URL: 'postgres://lab.invalid/lab', DATABASE_SSL: 'false',
  RAZORPAY_KEY_ID: 'rzp_test_lab', RAZORPAY_KEY_SECRET: 'lab', RAZORPAY_WEBHOOK_SECRET: 'lab-hook' });
const log = console.log; console.log = console.warn = console.error = () => {};
const db = new PGlite(); let tail = Promise.resolve();
const run = async (q, v) => { const r = v ? await db.query(q, v) : (await db.exec(q)).at(-1) || { rows: [] };
  return { rows: r.rows, rowCount: r.rows.length || r.affectedRows || 0 }; };
class Pool { on() {} async connect() { let free; const before = tail; tail = new Promise(r => free = r); await before; return { query: run, release: free }; }
  async query(q, v) { const c = await this.connect(); try { return await c.query(q, v); } finally { c.release(); } } }
let made = 0; class Razorpay { constructor() { this.orders = { create: async o => ({ id: `order_lab${++made}`, amount: o.amount, currency: o.currency }) }; } }
const load = Module._load;
Module._load = function (name, parent, ...rest) {
  if (name === 'pg') return { Pool }; if (name === 'razorpay') return Razorpay;
  if (/middleware\/customerAuth$/.test(name)) return (req, _res, next) => { req.user = { uid: 'u1', email: 'lab@example.com', signInProvider: 'lab' }; next(); };
  if (/utils\/mailer$/.test(name)) return { triggerEmailNotification() {} };
  return load.call(this, name, parent, ...rest);
};
(async () => {
  const store = require(path.join(app_dir, 'store.js'));
  for (let i = 0; i < 100; i++) { const c = await store.pool.connect(); const r = await c.query("SELECT to_regclass('newsletter_broadcasts') t").catch(() => ({ rows: [{}] })); c.release(); if (r.rows[0].t) break; await new Promise(r => setTimeout(r, 100)); }
  await store.pool.query(`INSERT INTO products (id,name,price,stock,status,moq,increment,pricing_rules,track_stock) VALUES ('lab-card','Lab card',10,1000000,'Active',1,1,'{"version":1,"gstRateBps":1800}',TRUE)`);
  const express = require(path.join(app_dir, 'node_modules/express')); const app = express();
  const requests = [], started = Date.now();
  app.use((req, res, next) => { const at = performance.now(), offset = Date.now() - started;
    res.on('finish', () => requests.push({ offset_ms: offset, method: req.method, route: req.path, status: res.statusCode, duration_ms: +(performance.now() - at).toFixed(1), id: req.get('x-lab-id') })); next(); });
  app.use(express.json({ verify: (req, _r, b) => { req.rawBody = b; } })); app.use('/api/orders', require(path.join(app_dir, 'routes/orders.js')));
  const server = http.createServer(app).listen(0, '127.0.0.1'); await new Promise(r => server.once('listening', r));
  const base = `http://127.0.0.1:${server.address().port}/api/orders`;
  const post = async (path, headers, body) => { const id = crypto.randomUUID(); const r = await fetch(base + path, { method: 'POST', headers: { 'content-type': 'application/json', 'x-lab-id': id, ...headers }, body }); return { id, http: r.status, ...(await r.json().catch(() => ({}))) }; };
  const checks = {};
  const buy = async (key, quantity, pincode = '560001') => {
    const a = await post('/checkout', { 'idempotency-key': key }, JSON.stringify({ items: [{ productId: 'lab-card', quantity, options: {}, customizationRefs: [] }],
      address: { name: 'Lab', phone: '9876543210', line1: '1 Main Road', line2: '', city: 'Bengaluru', state: 'Karnataka', pincode }, paymentMethod: 'ONLINE' }));
    const saved = a.orderId && await store.getOrderById(a.orderId);
    checks[a.id] = { key: crypto.createHash('sha256').update(key).digest('hex').slice(0, 8), requested_quantity: quantity, pincode_characters: pincode.length, order: a.orderId ?? null, order_quantity: saved?.items[0].quantity ?? null, code: a.code ?? null };
    return a;
  };
  // Every 10th shopper changes the cart while the page keeps its key. Every 15th types the PIN code with a space.
  const until = Date.now() + Number(process.argv[3]) * 1000; let n = 0; const busy = [];
  while (Date.now() < until) {
    n++; const key = `shopper-${n}-${crypto.randomUUID()}`, me = n;
    busy.push((async () => {
      if (me % 15 === 0) { await buy(key, 10, '560 001'); await buy(key, 10); return; }
      await buy(key, 10);
      if (me % 10 === 0) { await new Promise(r => setTimeout(r, 900)); await buy(key, 100); }
    })());
    await new Promise(r => setTimeout(r, 500 + Math.random() * 500));
  }
  await Promise.all(busy); await new Promise(r => setTimeout(r, 200));
  log(JSON.stringify({ service: 'customworks-checkout', commit: process.argv[4], recorded_at: new Date(started).toISOString(), seconds: Number(process.argv[3]),
    requests: requests.map(({ id, ...r }) => ({ ...r, ...checks[id] })) }));
  process.exit(0);
})().catch(e => { process.stderr.write(String(e.stack || e)); process.exit(2); });
