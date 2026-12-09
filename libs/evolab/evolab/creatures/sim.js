/* Gait Lab simulator: soft-body creatures made of square cells joined by springs. Some cells are muscles.
   A creature is a body plus a brain. The brain is either an open-loop rhythm ("cpg") or a small neural
   network that reads senses (touch, balance, motion, height, vision, goal direction, a clock) and drives
   the muscles. Bodies and brains are evolved together. Shared by the page, its workers and the node tests. */
(function (root) {
"use strict";
const CW = 6, CH = 5, DT = 1 / 360, GRAV = 9.8, AMP = 0.3, CTRL = 6;   /* the brain thinks every 6 physics steps (60 Hz) */
const SOFT = 1, BONE = 2, MUSCLE = 3;
const KS = { 1: 150, 2: 1000, 3: 360 };
function mulberry(a) { return function () { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
const gauss = (r) => { let u = 0; for (let i = 0; i < 4; i++) u += r(); return (u - 2) * 1.7; };
const clamp = (v, a, b) => v < a ? a : v > b ? b : v;

/* ---------------- brains ---------------- */
const SENSE = [
  ["touch", "Touch", 3, "Which parts of the body are on the ground: back, middle, front."],
  ["tilt", "Balance", 2, "Which way the body is leaning."],
  ["vel", "Motion", 2, "How fast the body moves sideways and up or down."],
  ["height", "Height", 1, "How high the body’s centre is above the ground."],
  ["vision", "Vision", 3, "The shape of the ground a few cells ahead."],
  ["goal", "Goal sense", 2, "Which way, and how far, the target is."],
  ["clock", "Rhythm", 2, "An internal oscillator, so the brain can keep time."],
];
const BRAIN_PRESETS = {
  rhythm: { type: "cpg" },
  reactive: { type: "nn", h: 8, k: 4, rec: false, sens: { touch: 1, tilt: 1, vel: 1, height: 1, vision: 0, goal: 0, clock: 0 } },
  rhythmic: { type: "nn", h: 8, k: 4, rec: false, sens: { touch: 1, tilt: 1, vel: 1, height: 1, vision: 0, goal: 0, clock: 1 } },
  explorer: { type: "nn", h: 12, k: 5, rec: true, sens: { touch: 1, tilt: 1, vel: 1, height: 1, vision: 1, goal: 1, clock: 1 } },
};
const cloneSpec = (s) => JSON.parse(JSON.stringify(s));
const nInputs = (s) => SENSE.reduce((a, [id, , n]) => a + (s.sens[id] ? n : 0), 0);
const nWeights = (s) => { const I = nInputs(s), H = s.h, K = s.k; return H * I + H + (s.rec ? H * H : 0) + K * H + K; };
function randomWeights(spec, rnd) { const I = Math.max(1, nInputs(spec)), H = spec.h, w = new Array(nWeights(spec)); let i = 0; const sd1 = 1.4 / Math.sqrt(I), sd2 = 1.2 / Math.sqrt(H);
  for (let a = 0; a < H * I; a++) w[i++] = gauss(rnd) * sd1; for (let a = 0; a < H; a++) w[i++] = 0; if (spec.rec) for (let a = 0; a < H * H; a++) w[i++] = gauss(rnd) * .5 / Math.sqrt(H);
  for (let a = 0; a < spec.k * H; a++) w[i++] = gauss(rnd) * sd2; for (let a = 0; a < spec.k; a++) w[i++] = 0; return w; }

/* ---------------- terrain ---------------- */
class Terrain {
  constructor(name = "flat", seed = 1) {
    this.name = name; this.x0 = -50; this.dx = .25; this.n = 1000; this.h = new Float32Array(this.n); this.mu = 0.9; this.cdrag = 0;
    const r = mulberry(seed * 977 + 13), x = (i) => this.x0 + i * this.dx;
    const ph = [r() * 6, r() * 6, r() * 6];
    for (let i = 0; i < this.n; i++) {
      const X = x(i), ramp = Math.max(0, Math.min(1, (X - 3) / 5)); let h = 0;
      if (name === "hills") h = ramp * (.55 * Math.sin(X * .55 + ph[0]) + .4 * Math.sin(X * .23 + ph[1]) + .15 * Math.sin(X * 1.3 + ph[2]));
      else if (name === "steps") { const k = Math.max(0, Math.floor((X - 4) / 4.5)), f = Math.max(0, Math.min(1, ((X - 4) - k * 4.5) / .9)); h = k > 0 || X > 4 ? k * .4 + (X > 4 ? f * .4 : 0) : 0; if (X <= 4) h = 0; }
      else if (name === "rubble") h = ramp * (.22 * Math.sin(X * 2.9 + ph[0]) + .18 * Math.sin(X * 4.7 + ph[1]) + .12 * Math.sin(X * 1.7 + ph[2]));
      else if (name === "slope") h = Math.max(0, X - 3) * .16;
      else if (name === "hurdles") { const u = ((X - 7) % 7 + 7) % 7; if (X > 6.5) h = .9 * Math.max(0, Math.min(1, u / .6, (1.9 - u) / .6)); }
      else if (name === "pits") { const u = ((X - 8) % 8 + 8) % 8; if (X > 7.5) h = -1.4 * Math.max(0, Math.min(1, u / .7, (2.6 - u) / .7)); }
      this.h[i] = h;
    }
    if (name === "ice") this.mu = .1; if (name === "sand") { this.mu = .9; this.cdrag = 3.2; }
  }
  height(x) { let u = (x - this.x0) / this.dx; if (u < 0) return this.h[0]; if (u >= this.n - 1) return this.h[this.n - 1]; const i = u | 0, f = u - i; return this.h[i] * (1 - f) + this.h[i + 1] * f; }
  slope(x) { const u = (x - this.x0) / this.dx; if (u < 0 || u >= this.n - 1) return 0; const i = u | 0; return (this.h[i + 1] - this.h[i]) / this.dx; }
  sculpt(x, dy, rad) { for (let i = 0; i < this.n; i++) { const d = Math.abs(this.x0 + i * this.dx - x); if (d < rad) { const w = .5 + .5 * Math.cos(Math.PI * d / rad); this.h[i] = Math.max(-4, Math.min(8, this.h[i] + dy * w)); } } }
  clone() { const t = Object.create(Terrain.prototype); Object.assign(t, this); t.h = Float32Array.from(this.h); return t; }
}

/* ---------------- genomes ---------------- */
function components(cells) {
  const seen = new Int8Array(CW * CH), comps = [];
  for (let s = 0; s < CW * CH; s++) if (cells[s] && !seen[s]) { const q = [s], c = []; seen[s] = 1; while (q.length) { const a = q.pop(); c.push(a); const r = (a / CW) | 0, k = a % CW; [[r - 1, k], [r + 1, k], [r, k - 1], [r, k + 1]].forEach(([rr, kk]) => { if (rr < 0 || kk < 0 || rr >= CH || kk >= CW) return; const b = rr * CW + kk; if (cells[b] && !seen[b]) { seen[b] = 1; q.push(b); } }); } comps.push(c); }
  return comps;
}
function repair(g, rnd) {
  const cs = components(g.cells); if (cs.length > 1) { cs.sort((a, b) => b.length - a.length); for (let i = 1; i < cs.length; i++) cs[i].forEach((c) => g.cells[c] = 0); }
  const idx = []; g.cells.forEach((c, i) => c && idx.push(i));
  if (!idx.some((i) => g.cells[i] === MUSCLE)) g.cells[idx[(rnd() * idx.length) | 0]] = MUSCLE;
  return g;
}
function randomGenome(rnd, spec) {
  spec = spec || BRAIN_PRESETS.rhythm;
  const cells = new Array(CW * CH).fill(0), phase = Array.from({ length: CW * CH }, () => rnd() * 6.283);
  const n = 5 + ((rnd() * 9) | 0); let cur = [[(CH - 1), (rnd() * CW) | 0]]; cells[cur[0][0] * CW + cur[0][1]] = 1;
  let count = 1; while (count < n) { const [r, k] = cur[(rnd() * cur.length) | 0], d = [[-1, 0], [1, 0], [0, -1], [0, 1]][(rnd() * 4) | 0], rr = r + d[0], kk = k + d[1]; if (rr < 0 || kk < 0 || rr >= CH || kk >= CW || cells[rr * CW + kk]) continue; cells[rr * CW + kk] = 1; cur.push([rr, kk]); count++; }
  for (let i = 0; i < cells.length; i++) if (cells[i]) { const u = rnd(); cells[i] = u < .55 ? MUSCLE : u < .8 ? SOFT : BONE; }
  const g = { cells, phase, freq: 1.2 + rnd() * 1.6, spec };
  if (spec.type === "nn") { g.ch = Array.from({ length: CW * CH }, () => (rnd() * spec.k) | 0); g.w = randomWeights(spec, rnd); }
  return repair(g, rnd);
}
/* give a hand-drawn body (cells only) a brain of the chosen kind */
function withBrain(cells, spec, rnd) {
  const g = { cells: cells.slice(), phase: Array.from({ length: CW * CH }, () => rnd() * 6.283), freq: 1.2 + rnd() * 1.6, spec };
  if (spec.type === "nn") { g.ch = Array.from({ length: CW * CH }, () => (rnd() * spec.k) | 0); g.w = randomWeights(spec, rnd); }
  return repair(g, rnd);
}
function mutate(g, rnd, lock, k = 1) {
  const nn = g.spec && g.spec.type === "nn", c = { cells: g.cells.slice(), phase: g.phase.slice(), freq: g.freq, spec: g.spec };
  if (nn) {
    c.ch = g.ch.slice(); c.w = g.w.slice(); const p = Math.min(.6, .05 + .12 * k), s = .12 + .3 * k;
    for (let i = 0; i < c.w.length; i++) { const u = rnd(); if (u < p) c.w[i] += gauss(rnd) * s; else if (u > 1 - .006 * k) c.w[i] = gauss(rnd) * .6; }
    for (let i = 0; i < c.cells.length; i++) if (c.cells[i] === MUSCLE && rnd() < .05 * k) c.ch[i] = (rnd() * g.spec.k) | 0;
  } else for (let i = 0; i < c.cells.length; i++) if (c.cells[i] === MUSCLE || lock) { if (rnd() < .22 * k) c.phase[i] += gauss(rnd) * (.35 + .55 * k); }
  if (rnd() < .3 * k) c.freq = Math.max(.8, Math.min(4, c.freq * Math.exp(gauss(rnd) * .12)));
  if (!lock) {
    for (let i = 0; i < c.cells.length; i++) if (c.cells[i] && rnd() < .07 * k) c.cells[i] = [SOFT, BONE, MUSCLE][(rnd() * 3) | 0];
    if (rnd() < .3 * k) { const cand = []; for (let i = 0; i < c.cells.length; i++) if (!c.cells[i]) { const r = (i / CW) | 0, kk = i % CW; if ([[r - 1, kk], [r + 1, kk], [r, kk - 1], [r, kk + 1]].some(([a, b]) => a >= 0 && b >= 0 && a < CH && b < CW && c.cells[a * CW + b])) cand.push(i); } if (cand.length) { const i = cand[(rnd() * cand.length) | 0]; c.cells[i] = [SOFT, BONE, MUSCLE, MUSCLE][(rnd() * 4) | 0]; c.phase[i] = rnd() * 6.283; if (nn) c.ch[i] = (rnd() * g.spec.k) | 0; } }
    if (rnd() < .22 * k) { const idx = []; c.cells.forEach((v, i) => v && idx.push(i)); if (idx.length > 4) c.cells[idx[(rnd() * idx.length) | 0]] = 0; }
    repair(c, rnd);
  }
  return c;
}
function crossover(a, b, rnd) {
  const cut = 1 + ((rnd() * (CW - 1)) | 0), flip = rnd() < .5, nn = a.spec && a.spec.type === "nn", c = { cells: new Array(CW * CH), phase: new Array(CW * CH), freq: rnd() < .5 ? a.freq : b.freq, spec: a.spec };
  if (nn) c.ch = new Array(CW * CH);
  for (let i = 0; i < CW * CH; i++) { const left = (i % CW) < cut, src = left !== flip ? a : b; c.cells[i] = src.cells[i]; c.phase[i] = src.phase[i]; if (nn) c.ch[i] = src.ch[i]; }
  if (nn) { const at = (rnd() * a.w.length) | 0; c.w = a.w.slice(0, at).concat(b.w.slice(at)); }
  if (!c.cells.some((v) => v)) return mutate(a, rnd, false);
  return repair(c, rnd);
}

/* ---------------- the body in motion ---------------- */
const REACH = [9, -4, 11, -6, 13, -2, 14, -8];   /* flag positions relative to the start, visited in order */
class Sim {
  constructor(g, terrain, o = {}) {
    this.goal = o.goal || "run"; this.secs = o.secs || 8; this.grav = o.grav == null ? GRAV : o.grav; this.fric = o.fric == null ? 1 : o.fric; this.k = 0; this.peak = -1e9;
    this.dt = o.dt || DT; this.g = g; this.terrain = terrain; this.t = 0; this.dead = false; this.slow = 1;
    const nodeId = new Map(), P = [], cellList = [], cells = g.cells;
    const nid = (i, j) => { const k = j * (CW + 1) + i; if (!nodeId.has(k)) { nodeId.set(k, P.length); P.push([i, CH - j]); } return nodeId.get(k); };
    const sa = [], sb = [], sk = [], sc = [], sm = [], sph = [], sch = [], rest = [];
    for (let r = 0; r < CH; r++) for (let k = 0; k < CW; k++) { const ty = cells[r * CW + k]; if (!ty) continue; const a = nid(k, r), b = nid(k + 1, r), c = nid(k + 1, r + 1), d = nid(k, r + 1);
      cellList.push({ ty, n: [a, b, c, d], ph: g.phase[r * CW + k], ch: g.ch ? g.ch[r * CW + k] : 0, r, k });
      [[a, b], [b, c], [c, d], [d, a], [a, c], [b, d]].forEach(([p, q]) => { sa.push(p); sb.push(q); sk.push(KS[ty]); sc.push(.1 * Math.sqrt(KS[ty])); sm.push(ty === MUSCLE ? 1 : 0); sph.push(g.phase[r * CW + k]); sch.push(g.ch ? g.ch[r * CW + k] : 0); rest.push(Math.hypot(P[p][0] - P[q][0], P[p][1] - P[q][1])); }); }
    const n = P.length; this.n = n; this.cells = cellList;
    this.px = new Float64Array(n); this.py = new Float64Array(n); this.vx = new Float64Array(n); this.vy = new Float64Array(n); this.m = new Float64Array(n).fill(0); this.fx = new Float64Array(n); this.fy = new Float64Array(n);
    cellList.forEach((c) => c.n.forEach((i) => this.m[i] += .25));
    let minx = 1e9, miny = 1e9; P.forEach(([x, y]) => { minx = Math.min(minx, x); miny = Math.min(miny, y); });
    let top = -1e9; for (let i = 0; i < n; i++) { const x = P[i][0] - minx, y = P[i][1] - miny; this.px[i] = x; top = Math.max(top, terrain.height(x) - y); }
    for (let i = 0; i < n; i++) this.py[i] = P[i][1] - miny + top + .03;
    this.sa = Int16Array.from(sa); this.sb = Int16Array.from(sb); this.sk = Float64Array.from(sk); this.sc = Float64Array.from(sc); this.sm = Uint8Array.from(sm); this.sph = Float64Array.from(sph); this.sch = Uint8Array.from(sch); this.rest = Float64Array.from(rest);
    this.w = 2 * Math.PI * g.freq; this.x0 = this.com(); this.y0 = this.comY();
    this.spec = g.spec || BRAIN_PRESETS.rhythm; this.nn = this.spec.type === "nn"; this.amp = this.spec.amp || AMP;
    this.legIdx = 0; this.prevX = this.x0; this.tx = this.x0 + REACH[0]; this.freeTarget = false;
    if (this.nn) {
      const sp = this.spec; this.I = Math.max(1, nInputs(sp)); this.H = sp.h; this.K = sp.k; this.W = Float64Array.from(g.w);
      this.inp = new Float64Array(this.I); this.hid = new Float64Array(this.H); this.hid2 = new Float64Array(this.H); this.u = new Float64Array(this.K); this.out = new Float64Array(this.K);
      let ym = 0; for (let i = 0; i < n; i++) ym += this.py[i]; ym /= n; this.isTop = Uint8Array.from({ length: n }, (_, i) => this.py[i] >= ym ? 1 : 0);
    }
  }
  com() { let s = 0, M = 0; for (let i = 0; i < this.n; i++) { s += this.px[i] * this.m[i]; M += this.m[i]; } return s / M; }
  comY() { let s = 0, M = 0; for (let i = 0; i < this.n; i++) { s += this.py[i] * this.m[i]; M += this.m[i]; } return s / M; }
  setTarget(x) { this.freeTarget = true; this.tx = x; }
  /* where the goal is, as a number in [-1, 1] the brain can read */
  goalSense(cx) { if (this.goal === "reach") return clamp((this.tx - cx) / 6, -1, 1); return this.goal === "back" ? -1 : this.goal === "jump" ? 0 : 1; }
  control() {
    const sp = this.spec, S = sp.sens, n = this.n, px = this.px, py = this.py, vx = this.vx, vy = this.vy, m = this.m, tr = this.terrain, x = this.inp, cx = this.com(), cy = this.comY(), gh = tr.height(cx);
    const gs = this.goalSense(cx), dir = gs < 0 ? -1 : 1; let i = 0;
    if (S.touch) { const c = [0, 0, 0], cnt = [0, 0, 0]; for (let j = 0; j < n; j++) { const d = px[j] - cx, b = d < -.9 ? 0 : d > .9 ? 2 : 1; cnt[b]++; if (py[j] - tr.height(px[j]) < .06) c[b]++; } for (let b = 0; b < 3; b++) x[i++] = cnt[b] ? c[b] / cnt[b] : 0; }
    if (S.tilt) { let tx = 0, ty = 0, tn = 0, bx = 0, by = 0, bn = 0; for (let j = 0; j < n; j++) if (this.isTop[j]) { tx += px[j]; ty += py[j]; tn++; } else { bx += px[j]; by += py[j]; bn++; } let dx = 0, dy = 1; if (tn && bn) { dx = tx / tn - bx / bn; dy = ty / tn - by / bn; const L = Math.hypot(dx, dy) || 1; dx /= L; dy /= L; } x[i++] = dx; x[i++] = dy; }
    if (S.vel) { let sx = 0, sy = 0, M = 0; for (let j = 0; j < n; j++) { sx += vx[j] * m[j]; sy += vy[j] * m[j]; M += m[j]; } x[i++] = clamp(sx / M / 4, -1, 1); x[i++] = clamp(sy / M / 4, -1, 1); }
    if (S.height) x[i++] = clamp((cy - gh) / 2.5, -1, 1);
    if (S.vision) { x[i++] = clamp((tr.height(cx + dir * 1.2) - gh) / 1.5, -1, 1); x[i++] = clamp((tr.height(cx + dir * 2.6) - gh) / 1.5, -1, 1); x[i++] = clamp((tr.height(cx + dir * 4.6) - gh) / 1.5, -1, 1); }
    if (S.goal) { x[i++] = gs; x[i++] = this.goal === "reach" ? clamp((tr.height(this.tx) - cy) / 3, -1, 1) : 0; }
    if (S.clock) { x[i++] = Math.sin(this.w * this.t); x[i++] = Math.cos(this.w * this.t); }
    const I = this.I, H = this.H, K = this.K, W = this.W, hid = this.hid, nh = this.hid2; let o = 0;
    for (let h = 0; h < H; h++) { let s = 0; for (let a = 0; a < I; a++) s += W[o + a] * x[a]; o += I; nh[h] = s; }
    for (let h = 0; h < H; h++) nh[h] += W[o + h]; o += H;
    if (sp.rec) { for (let h = 0; h < H; h++) { let s = 0; for (let a = 0; a < H; a++) s += W[o + a] * hid[a]; o += H; nh[h] += s; } }
    for (let h = 0; h < H; h++) hid[h] = Math.tanh(nh[h]);
    for (let c = 0; c < K; c++) { let s = 0; for (let h = 0; h < H; h++) s += W[o + h] * hid[h]; o += H; this.out[c] = s; }
    for (let c = 0; c < K; c++) { this.out[c] = Math.tanh(this.out[c] + W[o + c]); this.u[c] += (this.out[c] - this.u[c]) * .45; }
  }
  act(i) { return Math.sin(this.w * this.t + this.sph[i]) * Math.min(1, this.t / .6); }
  step() {
    const DT = this.dt, { px, py, vx, vy, fx, fy, m, sa, sb, sk, sc, sm, sph, sch, rest, n } = this, tr = this.terrain, w = this.w, t = this.t, ramp = Math.min(1, t / .6), G = this.grav, mu = tr.mu * this.fric, nn = this.nn, u = this.u;
    if (nn && this.k % CTRL === 0) this.control();
    for (let i = 0; i < n; i++) { fx[i] = 0; fy[i] = -G * m[i]; }
    for (let s = 0; s < sa.length; s++) {
      const a = sa[s], b = sb[s]; let dx = px[b] - px[a], dy = py[b] - py[a]; const L = Math.hypot(dx, dy) || 1e-9; dx /= L; dy /= L;
      const r0 = rest[s] * (sm[s] ? 1 + this.amp * ramp * (nn ? u[sch[s]] : Math.sin(w * t + sph[s])) : 1), rv = (vx[b] - vx[a]) * dx + (vy[b] - vy[a]) * dy, f = sk[s] * (L - r0) + sc[s] * rv;
      fx[a] += f * dx; fy[a] += f * dy; fx[b] -= f * dx; fy[b] -= f * dy;
    }
    for (let i = 0; i < n; i++) {
      const h = tr.height(px[i]), pen = h - py[i];
      if (pen > 0) {
        const sl = tr.slope(px[i]), nl = Math.hypot(sl, 1), nx = -sl / nl, ny = 1 / nl, vn = vx[i] * nx + vy[i] * ny, tx = ny, ty = -nx, vt = vx[i] * tx + vy[i] * ty;
        let Fn = 3200 * pen - 45 * vn; if (Fn < 0) Fn = 0; const Ft = -mu * Fn * Math.tanh(vt / .08) - tr.cdrag * vt;
        fx[i] += Fn * nx + Ft * tx; fy[i] += Fn * ny + Ft * ty;
      }
    }
    for (let i = 0; i < n; i++) {
      vx[i] += fx[i] / m[i] * DT; vy[i] += fy[i] / m[i] * DT; vx[i] *= 1 - .15 * DT; vy[i] *= 1 - .15 * DT;
      px[i] += vx[i] * DT; py[i] += vy[i] * DT;
      if (!(Math.abs(px[i]) < 1e4 && Math.abs(py[i]) < 1e4) || Math.abs(vx[i]) > 28 || Math.abs(vy[i]) > 28) this.dead = true;
    }
    this.t += DT; this.k++;
    if ((this.k & 15) === 0) {
      if (this.goal === "jump") { const y = this.comY(); if (y > this.peak) this.peak = y; }
      else if (this.goal === "reach" && !this.freeTarget && this.legIdx < REACH.length && Math.abs(this.com() - this.tx) < 1.1) { this.legIdx++; this.prevX = this.tx; if (this.legIdx < REACH.length) this.tx = this.x0 + REACH[this.legIdx]; }
    }
  }
  progress() { return this.com() - this.x0; }
  /* what the creature is scored on: run = distance, back = distance to the left, jump = rise of the centre,
     reach = flags collected (10 each) plus how close it got to the next one */
  score() {
    if (this.dead) return -50;
    if (this.goal === "jump") return Math.max(0, this.peak - this.y0);
    if (this.goal === "back") return -this.progress();
    if (this.goal === "reach") { if (this.legIdx >= REACH.length) return 10 * REACH.length; const L = Math.abs(this.tx - this.prevX) || 1; return 10 * this.legIdx + 10 * clamp(1 - Math.abs(this.com() - this.tx) / L, 0, 1); }
    return this.progress();
  }
}
function evaluate(g, terrain, o = {}) {
  const goal = o.goal || "run", secs = o.secs || 8, s = new Sim(g, terrain, o), N = Math.round(secs / s.dt), chk = Math.round(2.5 / s.dt);
  for (let i = 0; i < N && !s.dead; i++) { s.step(); if (i === chk && goal !== "jump" && Math.abs(s.progress()) < .25) break; }  /* stalled bodies are scored early: most of a population does nothing */
  return s.score();
}

/* a creature is judged on several grounds at once: the mean (generalist) or the weakest (no soft spots) */
function evaluateMany(g, terrains, o = {}, agg = "mean") {
  let sum = 0, mn = Infinity;
  for (const t of terrains) { const f = evaluate(g, t, o); sum += f; if (f < mn) mn = f; }
  return agg === "min" ? mn : sum / terrains.length;
}

/* ---------------- evolution ---------------- */
class Evo {
  constructor(terrain, seed = 1, size = 240, secs = 8, spec) { this.terrains = Array.isArray(terrain) ? terrain : [terrain]; this.terrain = this.terrains[0]; this.agg = "mean"; this.rnd = mulberry(seed); this.size = size; this.secs = secs; this.spec = spec || BRAIN_PRESETS.rhythm; this.gen = 0; this.lock = false; this.hist = []; this.records = []; this.stall = 0; this.goal = "run"; this.grav = GRAV; this.fric = 1; this.mut = 1; this.xover = .3; this.tour = 4; this.pop = Array.from({ length: size }, () => ({ g: randomGenome(this.rnd, this.spec), fit: null })); this.ranked = []; }
  opts() { return { goal: this.goal, secs: this.secs, grav: this.grav, fric: this.fric }; }
  seedFrom(g, lock) { this.lock = !!lock; this.stall = 0; this.spec = g.spec || this.spec; const mk = (i) => i === 0 ? g : this.lock ? (g.spec && g.spec.type === "nn" ? mutate(g, this.rnd, true, 1.2) : (() => { const c = mutate(g, this.rnd, true); c.phase = c.phase.map(() => this.rnd() * 6.283); return c; })()) : mutate(mutate(g, this.rnd, false), this.rnd, false); this.pop = Array.from({ length: this.size }, (_, i) => ({ g: mk(i), fit: null })); this.gen = 0; this.hist = []; this.records = []; this.ranked = []; }
  /* start from a hand-drawn body: every individual gets its own fresh brain; unless the body is locked, most also get a mutated body */
  seedBody(cells, lock) { this.lock = !!lock; this.stall = 0; const rnd = this.rnd; this.pop = Array.from({ length: this.size }, (_, i) => { let g = withBrain(cells, this.spec, rnd); if (!lock && i >= this.size * .25) g = mutate(mutate(g, rnd, false, 1.5), rnd, false, 1); return { g, fit: null }; }); this.gen = 0; this.hist = []; this.records = []; this.ranked = []; }
  evalAll(from = 0, to = this.pop.length) { const o = this.opts(); for (let i = from; i < to; i++) this.pop[i].fit = evaluateMany(this.pop[i].g, this.terrains, o, this.agg); }
  pick(pop) { let b = null; for (let k = 0; k < this.tour; k++) { const c = pop[(this.rnd() * pop.length) | 0]; if (!b || c.fit > b.fit) b = c; } return b; }
  finish() {
    const pop = this.pop, rnd = this.rnd; pop.sort((a, b) => b.fit - a.fit); this.gen++; this.ranked = pop.map((p) => ({ g: p.g, fit: p.fit }));
    const fits = pop.map((p) => p.fit), best = fits[0], med = fits[fits.length >> 1]; this.hist.push({ gen: this.gen, best, med, mean: fits.reduce((a, b) => a + b, 0) / fits.length });
    const rec = this.records[this.records.length - 1]; if (!rec || best > rec.fit * 1.04 + .1) { this.records.push({ gen: this.gen, g: pop[0].g, fit: best }); this.stall = 0; } else this.stall++;
    const n = this.size, elite = Math.max(4, Math.round(n * .03)), fresh = this.lock ? 0 : Math.round(n * (this.stall > 8 ? .12 : .04)), hot = this.stall > 5 ? 2 : 1;
    const next = pop.slice(0, elite).map((p) => ({ g: p.g, fit: p.fit }));
    for (let i = 0; i < fresh; i++) next.push({ g: randomGenome(rnd, this.spec), fit: null });
    while (next.length < n) {
      const a = this.pick(pop); let c;
      if (!this.lock && rnd() < this.xover) c = crossover(a.g, this.pick(pop).g, rnd); else c = a.g;
      c = mutate(c, rnd, this.lock, [.2, .35, .6, 1][(rnd() * 4) | 0] * this.mut * hot);
      next.push({ g: c, fit: null });
    }
    this.pop = next;
  }
  step() { this.evalAll(); this.finish(); }
}
const API = { CW, CH, DT, SOFT, BONE, MUSCLE, AMP, CTRL, REACH, SENSE, BRAIN_PRESETS, cloneSpec, nInputs, nWeights, mulberry, Terrain, Sim, Evo, randomGenome, withBrain, mutate, crossover, repair, evaluate, evaluateMany };
if (typeof module !== "undefined") module.exports = API; else root.GAIT = API;
})(typeof window !== "undefined" ? window : globalThis);
