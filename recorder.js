"use strict";
// Odds tick recorder for the arXiv study. A plain client of the public REST API:
// polls /kit/v1/markets per sport with `since`, diffs every outcome price against
// the last one seen, and appends each change to a gzipped NDJSON file.
//
//   PINNAPI_KEY=... node recorder.js [outDir]
//
// Line formats (one JSON value per line):
//   {"hdr":1,...}                                   file header
//   {"ev":id,"t":ms,"sport":n,"mode":"live"|"prematch","league":..,"home":..,"away":..,"starts":iso,"live_mode":..}
//   {"sc":id,"t":ms,"h":n,"a":n}                    score change (live)
//   [t_ms, event_id, key, price|null, prev|null, max|null, first(0/1)]   price tick
// key = "<period>|<market>|<line>|<side>", market in ml, sp, tot, tth, tta.
// price null = the outcome left the board (line pulled or period closed).

const fs = require("fs");
const path = require("path");
const zlib = require("zlib");

const KEY = process.env.PINNAPI_KEY;
const BASE = process.env.PINNAPI_BASE || "https://pinnapi.com";
const OUT = process.argv[2] || path.join(__dirname, "data");
const LIVE_MS = +(process.env.LIVE_MS || 2000);
const PRE_MS = +(process.env.PRE_MS || 15000);
const SPORTS = (process.env.SPORTS || "1,2,3,4,5,6,7,8,9,10,11,12").split(",").map(Number);
if (!KEY) { console.error("PINNAPI_KEY missing"); process.exit(1); }
fs.mkdirSync(OUT, { recursive: true });

let gz = null, day = "";
function out(v) {
  const d = new Date().toISOString().slice(0, 10);
  if (d !== day) {
    if (gz) gz.end();
    day = d;
    const f = path.join(OUT, `ticks-${new Date().toISOString().replace(/[-:]/g, "").slice(0, 13)}.ndjson.gz`);
    gz = zlib.createGzip({ level: 6 });
    gz.pipe(fs.createWriteStream(f));
    gz.write(JSON.stringify({ hdr: 1, started: Date.now(), live_ms: LIVE_MS, pre_ms: PRE_MS, sports: SPORTS }) + "\n");
    console.log(`writing ${f}`);
  }
  gz.write(JSON.stringify(v) + "\n");
}
setInterval(() => gz && gz.flush(zlib.constants.Z_SYNC_FLUSH), 20000);

const events = new Map(); // "mode:id" -> { prices: Map<key,[price,max]>, meta: string, score: string }
const stats = { polls: 0, errors: 0, ticks: 0, firsts: 0 };

function flatten(ev) {
  const m = new Map();
  for (const [pk, p] of Object.entries(ev.periods || {})) {
    if (!p || (p.status && p.status !== "open")) continue;
    const n = p.number != null ? p.number : pk.replace("num_", "");
    const meta = p.meta || {};
    const ml = p.money_line;
    if (ml) for (const s of ["home", "draw", "away"]) if (ml[s] != null) m.set(`${n}|ml||${s}`, [ml[s], meta.max_money_line ?? null]);
    for (const [l, r] of Object.entries(p.spreads || {})) {
      if (r.home != null) m.set(`${n}|sp|${l}|home`, [r.home, r.max ?? null]);
      if (r.away != null) m.set(`${n}|sp|${l}|away`, [r.away, r.max ?? null]);
    }
    for (const [l, r] of Object.entries(p.totals || {})) {
      if (r.over != null) m.set(`${n}|tot|${l}|over`, [r.over, r.max ?? null]);
      if (r.under != null) m.set(`${n}|tot|${l}|under`, [r.under, r.max ?? null]);
    }
    for (const side of ["home", "away"]) {
      for (const [l, r] of Object.entries((p.team_totals || {})[side] || {})) {
        const mk = side === "home" ? "tth" : "tta";
        if (r.over != null) m.set(`${n}|${mk}|${l}|over`, [r.over, r.max ?? null]);
        if (r.under != null) m.set(`${n}|${mk}|${l}|under`, [r.under, r.max ?? null]);
      }
    }
  }
  return m;
}

function ingest(ev, mode, sport, t) {
  const id = ev.event_id;
  let st = events.get(mode + ":" + id);
  const meta = JSON.stringify([ev.starts, ev.live_mode, ev.league_name, ev.home, ev.away]);
  if (!st) { st = { prices: new Map(), meta: "", score: "" }; events.set(mode + ":" + id, st); }
  if (st.meta !== meta) {
    st.meta = meta;
    out({ ev: id, t, sport, mode, league: ev.league_name, home: ev.home, away: ev.away, starts: ev.starts, live_mode: ev.live_mode, parent: ev.parent_id ?? null });
  }
  const m0 = ((ev.periods || {}).num_0 || {}).meta || {};
  if (m0.home_score != null || m0.away_score != null) {
    const sc = `${m0.home_score}-${m0.away_score}`;
    if (sc !== st.score) { st.score = sc; out({ sc: id, t, h: m0.home_score ?? null, a: m0.away_score ?? null }); }
  }
  const cur = flatten(ev);
  for (const [k, [p, max]] of cur) {
    const old = st.prices.get(k);
    if (!old) { out([t, id, k, p, null, max, 1]); stats.firsts++; }
    else if (old[0] !== p) { out([t, id, k, p, old[0], max, 0]); stats.ticks++; }
    else if (old[1] !== max) { out([t, id, k, p, p, max, 0]); }
  }
  for (const [k, old] of st.prices) if (!cur.has(k)) out([t, id, k, null, old[0], null, 0]);
  st.prices = cur;
}

async function loop(sport, mode, every) {
  let since = 0;
  for (;;) {
    const t0 = Date.now();
    try {
      const u = `${BASE}/kit/v1/markets?sport_id=${sport}&event_type=${mode}` + (since ? `&since=${since}` : "");
      const r = await fetch(u, { headers: { "x-portal-apikey": KEY }, signal: AbortSignal.timeout(30000) });
      if (r.status === 429) { await new Promise((z) => setTimeout(z, 5000)); continue; }
      if (!r.ok) throw new Error("http " + r.status);
      const j = await r.json();
      const t = Date.now();
      stats.polls++;
      if (j.stale) out({ stale: 1, t, sport, mode });
      for (const ev of j.events || []) ingest(ev, mode, sport, t);
      if (typeof j.last === "number" && j.last > 0) since = j.last;
    } catch (e) {
      stats.errors++;
      out({ err: String(e.message || e), t: Date.now(), sport, mode });
    }
    const wait = every - (Date.now() - t0);
    if (wait > 0) await new Promise((z) => setTimeout(z, wait));
  }
}

SPORTS.forEach((s, i) => {
  setTimeout(() => loop(s, "live", LIVE_MS), i * 150);
  setTimeout(() => loop(s, "prematch", PRE_MS), 2000 + i * 1000);
});
setInterval(() => {
  console.log(`${new Date().toISOString()} polls=${stats.polls} errors=${stats.errors} ticks=${stats.ticks} firsts=${stats.firsts} events=${events.size}`);
}, 60000);
for (const sig of ["SIGINT", "SIGTERM"]) process.on(sig, () => { if (gz) gz.end(() => process.exit(0)); else process.exit(0); });
