/* Bridge between Python and the soft-body engine (sim.js). Reads one JSON command on stdin, prints JSON lines on stdout.
   Commands: evolve, rollout, score.  Not meant to be run by hand: use petrilab.creatures. */
"use strict";
const path = require("path"), { Worker, isMainThread, parentPort, workerData } = require("worker_threads");
const G = require("./sim.js");

function terrain(t) {
  const T = new G.Terrain(t.name || "flat", t.seed || 1);
  if (t.heights) { T.h = Float32Array.from(t.heights); }
  (t.sculpt || []).forEach(([x, dy, rad]) => T.sculpt(x, dy, rad));
  if (t.mu != null) T.mu = t.mu;
  if (t.drag != null) T.cdrag = t.drag;
  return T;
}
function spec(b) { return typeof b === "string" ? G.cloneSpec(G.BRAIN_PRESETS[b]) : b; }

if (!isMainThread) {                      /* ---- worker: score a slice of genomes ---- */
  parentPort.on("message", (m) => {
    const T = m.grounds.map(terrain), out = m.genomes.map((g) => G.evaluateMany(g, T, m.opts, m.agg));
    parentPort.postMessage({ id: m.id, out });
  });
  return;
}

const out = (o) => process.stdout.write(JSON.stringify(o) + "\n");
let buf = ""; process.stdin.on("data", (d) => buf += d); process.stdin.on("end", () => main(JSON.parse(buf)).catch((e) => { out({ type: "error", message: String(e && e.stack || e) }); process.exit(1); }));

async function main(c) {
  if (c.cmd === "rollout") return rollout(c);
  if (c.cmd === "score") return score(c);
  if (c.cmd === "evolve") return evolve(c);
  throw new Error("unknown command " + c.cmd);
}

function rollout(c) {
  const T = terrain(c.ground), g = c.genome, fps = c.fps || 30, secs = c.secs || 8;
  const o = { goal: c.goal || "run", secs, grav: c.grav, fric: c.fric };
  const s = new G.Sim(g, T, o), N = Math.round(secs / s.dt), every = Math.max(1, Math.round(1 / s.dt / fps)), frames = [], r3 = (v) => Math.round(v * 1000) / 1000;
  const snap = () => { const f = new Array(s.n * 2); for (let i = 0; i < s.n; i++) { f[2 * i] = r3(s.px[i]); f[2 * i + 1] = r3(s.py[i]); } return f; };
  const act = [], tg = []; const grab = () => { act.push(Array.from(s.nn ? s.u : [])); tg.push(r3(s.tx)); };
  frames.push(snap()); grab();
  for (let i = 1; i <= N && !s.dead; i++) { s.step(); if (i % every === 0) { frames.push(snap()); grab(); } }
  const xs = [], hs = []; const x0 = c.view ? c.view[0] : -4, x1 = c.view ? c.view[1] : 120;
  for (let x = x0; x <= x1; x += .25) { xs.push(r3(x)); hs.push(r3(T.height(x))); }
  out({ type: "result", fps: 1 / (every * s.dt), score: s.score(), dead: s.dead, progress: s.progress(), x0: s.x0, goal: o.goal, flags: s.legIdx || 0, tx: tg,
        cells: s.cells.map((q) => ({ ty: q.ty, n: q.n, ph: q.ph, ch: q.ch })), frames, ground: { x: xs, h: hs } });
}

function score(c) {
  const T = c.grounds.map(terrain), o = { goal: c.goal || "run", secs: c.secs || 8, grav: c.grav, fric: c.fric };
  out({ type: "result", matrix: c.genomes.map((g) => T.map((t) => G.evaluate(g, t, o))) });
}

async function evolve(c) {
  const grounds = c.grounds, T = grounds.map(terrain), sp = spec(c.brain || "rhythm");
  const evo = new G.Evo(T, c.seed || 1, c.pop || 240, c.secs || 8, sp);
  Object.assign(evo, { goal: c.goal || "run", grav: c.grav == null ? 9.8 : c.grav, fric: c.fric == null ? 1 : c.fric, mut: c.mut || 1, xover: c.xover == null ? .3 : c.xover, tour: c.tour || 4, agg: c.agg || "mean" });
  if (c.seed_genome) evo.seedFrom(c.seed_genome, !!c.lock); else if (c.seed_body) evo.seedBody(c.seed_body, !!c.lock);
  const nW = Math.max(1, Math.min(c.workers || 2, 16)), workers = [];
  for (let i = 0; i < nW; i++) workers.push(new Worker(__filename));
  const evalAll = () => new Promise((res) => {
    const pop = evo.pop, per = Math.ceil(pop.length / nW); let left = 0;
    workers.forEach((w, k) => {
      const lo = k * per, hi = Math.min(pop.length, lo + per); if (lo >= hi) return; left++;
      w.once("message", (m) => { for (let i = 0; i < m.out.length; i++) pop[lo + i].fit = m.out[i]; if (--left === 0) res(); });
      w.postMessage({ id: k, genomes: pop.slice(lo, hi).map((p) => p.g), grounds, opts: evo.opts(), agg: evo.agg });
    });
  });
  const t0 = Date.now(), gens = c.gens || 30;
  for (let gi = 0; gi < gens; gi++) {
    await evalAll(); evo.finish();
    const h = evo.hist[evo.hist.length - 1];
    out({ type: "progress", gen: h.gen, of: gens, best: h.best, med: h.med, mean: h.mean, records: evo.records.length, sec: (Date.now() - t0) / 1000 });
  }
  workers.forEach((w) => w.terminate());
  out({ type: "result", history: evo.hist, records: evo.records.map((r) => ({ gen: r.gen, fit: r.fit, g: r.g })), top: evo.ranked.slice(0, 12).map((r) => ({ fit: r.fit, g: r.g })), spec: sp });
}
