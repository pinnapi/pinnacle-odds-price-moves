"use strict";
// Read-only timing probe. Polls the same live boards at the upstream store and at
// the feed's HTTP interface and writes every observed change of an event's prices.
// usage: node latency-probe.js <out.ndjson.gz> [sports=1,3] [seconds=540]
const fs = require("fs"), zlib = require("zlib"), crypto = require("crypto");

const KEY = process.env.PINNAPI_KEY;
const FEED = process.env.PINNAPI_BASE || "https://pinnapi.com";
const STORE = process.env.STORE_BASE || "";
const HEALTH = process.env.HEALTH_URL || "";
const FEED_MS = +(process.env.FEED_MS || 150), STORE_MS = +(process.env.STORE_MS || 50);
const SPORTS = (process.argv[3] || "1,3").split(",").map(Number);
const END = Date.now() + (+process.argv[4] || 540) * 1000;

const gz = zlib.createGzip();
gz.pipe(fs.createWriteStream(process.argv[2]));
const w = (o) => gz.write(JSON.stringify(o) + "\n");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// Every numeric leaf under the four market types, as sorted "path=value" pairs.
// Values are cut to three decimals: the store serves 1.689 where the feed serves 1.6897.
function priceSig(ev) {
  const out = [];
  const walk = (o, path) => {
    if (typeof o === "number") out.push(path + "=" + Math.floor(o * 1000 + 1e-6));
    else if (o && typeof o === "object") for (const k of Object.keys(o)) walk(o[k], path + "/" + k);
  };
  for (const [pk, p] of Object.entries(ev.periods || {}))
    for (const m of ["money_line", "spreads", "totals", "team_totals"]) if (p && p[m]) walk(p[m], pk + "/" + m);
  return crypto.createHash("md5").update(out.sort().join(";")).digest("hex").slice(0, 12);
}

async function loop(src, base, sport, every, headers) {
  let since = null, prev = null;
  const last = new Map();
  while (Date.now() < END) {
    const t0 = Date.now(), p0 = performance.now();
    try {
      const r = await fetch(`${base}/kit/v1/markets?sport_id=${sport}&event_type=live` + (since != null ? `&since=${since}` : ""), { headers });
      if (!r.ok) { w({ err: src, t: t0, code: r.status }); await r.arrayBuffer(); }
      else {
        const d = await r.json();
        const t1 = Date.now();
        w({ q: src, t: t1, ms: +(performance.now() - p0).toFixed(2), n: (d.events || []).length, sp: sport, full: since == null ? 1 : 0 });
        for (const ev of d.events || []) {
          const sig = priceSig(ev);
          if (last.get(ev.event_id) === sig) continue;
          last.set(ev.event_id, sig);
          w({ o: src, t: t1, tp: prev, sp: sport, id: ev.event_id, sig, ua: ev.updated_at, full: since == null ? 1 : 0 });
        }
        since = d.last; prev = t1;
      }
    } catch (e) { w({ err: src, t: t0, msg: String(e).slice(0, 120) }); }
    const wait = every - (Date.now() - t0);
    if (wait > 0) await sleep(wait);
  }
}

async function health() {
  while (HEALTH && Date.now() < END) {
    try {
      const d = await (await fetch(HEALTH)).json();
      w({ h: 1, t: Date.now(), lag: d.lag_ms, age: d.mqtt && d.mqtt.last_frame_age_ms, ok: d.status });
    } catch (e) { w({ err: "h", t: Date.now() }); }
    await sleep(1000);
  }
}

(async () => {
  w({ hdr: 1, t: Date.now(), sports: SPORTS, feed_ms: FEED_MS, store_ms: STORE_MS, feed: FEED, store: STORE });
  const jobs = [health()];
  for (const s of SPORTS) {
    if (STORE) jobs.push(loop("s", STORE, s, STORE_MS, {}));
    jobs.push(loop("f", FEED, s, FEED_MS, { "x-portal-apikey": KEY }));
  }
  await Promise.all(jobs);
  gz.end();
})();
