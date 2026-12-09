/* A line-for-line port of the petrilab village simulation (engine.py + quest.py) so the trained brains run in the browser.
   Everything here is deterministic given the rng; the page and the node test harness share this file. */
const K = { GRASS: 0, ROAD: 1, PLAZA: 2, WATER: 3, BRIDGE: 4, GATE: 5, HOUSE: 6, TREE: 7, FENCE: 8, ROCK: 9, SOLID: 10 };
const solidKind = (k) => k >= 6 && k <= 10;
const DX = new Float32Array(8), DY = new Float32Array(8);
for (let i = 0; i < 8; i++) { DX[i] = Math.fround(Math.cos(i * Math.PI / 4)); DY[i] = Math.fround(Math.sin(i * Math.PI / 4)); }
const RAY = 6, SAMPLES = 12, SPEED = 0.64, REACH = 1.15, N_IN = 37, N_HID = 16;
const O_WALL = 1, O_CART = 3, O_DOOR = 5;

function mulberry(seed) { return () => { seed |= 0; seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }

function b64bytes(s) { if (typeof atob === "function") { const r = atob(s), a = new Uint8Array(r.length); for (let i = 0; i < r.length; i++) a[i] = r.charCodeAt(i); return a; } return new Uint8Array(Buffer.from(s, "base64")); }

/* ------------------------------------------------------------ the village as the simulation sees it */
class World {
  constructor(v) {
    this.v = v; this.W = v.W; this.H = v.H; this.kind = b64bytes(v.kind);
    const n = this.W * this.H;
    this.wall = new Uint8Array(n); this.water = new Uint8Array(n); this.door = new Int16Array(n).fill(-1);
    for (let i = 0; i < n; i++) { const k = this.kind[i]; if (solidKind(k)) this.wall[i] = 1; if (k === K.WATER) this.water[i] = 1; }
    v.barriers.forEach((b) => b.cells.forEach(([x, y]) => { this.door[y * this.W + x] = b.index; }));
    this.carts = v.carts.map((c) => ({ ...c, cell: -1 }));
    this.S = v.stages.length;
    this.userCarts = [];
    this.fields();
  }
  openSet(s) { const o = new Set(); this.v.stages.forEach((st, i) => { if (st[0] === 2 && i <= s) o.add(st[3]); }); return o; }
  passable(open) {
    const n = this.W * this.H, p = new Uint8Array(n);
    for (let i = 0; i < n; i++) p[i] = (!this.wall[i] && !this.water[i]) ? 1 : 0;
    for (let i = 0; i < n; i++) if (this.door[i] >= 0) p[i] = open.has(this.door[i]) ? 1 : 0;
    return p;
  }
  bfs(p, gx, gy) {
    const W = this.W, H = this.H, D = new Float32Array(W * H).fill(Infinity), q = new Int32Array(W * H);
    let h = 0, t = 0; const g = gy * W + gx; D[g] = 0; q[t++] = g;
    while (h < t) {
      const c = q[h++], d = D[c] + 1, x = c % W, y = (c / W) | 0;
      if (x > 0 && p[c - 1] && D[c - 1] === Infinity) { D[c - 1] = d; q[t++] = c - 1; }
      if (x < W - 1 && p[c + 1] && D[c + 1] === Infinity) { D[c + 1] = d; q[t++] = c + 1; }
      if (y > 0 && p[c - W] && D[c - W] === Infinity) { D[c - W] = d; q[t++] = c - W; }
      if (y < H - 1 && p[c + W] && D[c + W] === Infinity) { D[c + W] = d; q[t++] = c + W; }
    }
    return D;
  }
  gradient(D, p) {
    const W = this.W, H = this.H, big = 1e6, G = new Float32Array(W * H * 2);
    const at = (x, y) => (x < 0 || y < 0 || x >= W || y >= H) ? big : (D[y * W + x] === Infinity ? big : D[y * W + x]);
    const ok = (x, y) => x >= 0 && y >= 0 && x < W && y < H && p[y * W + x] === 1;
    const offs = [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [1, -1], [-1, 1], [-1, -1]];
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      let best = at(x, y), vx = 0, vy = 0;
      for (const [dx, dy] of offs) {
        let nb = at(x + dx, y + dy);
        if (dx && dy) nb = (ok(x + dx, y) && ok(x, y + dy)) ? nb + 0.4 : big;
        if (nb < best - 1e-6) { best = nb; vx = dx; vy = dy; }
      }
      const m = Math.hypot(vx, vy) || 1e-6; G[(y * W + x) * 2] = vx / Math.max(m, 1e-6); G[(y * W + x) * 2 + 1] = vy / Math.max(m, 1e-6);
    }
    return G;
  }
  /* distance and arrow fields for every stage; called again whenever the map is edited */
  fields() {
    const S = this.S, n = this.W * this.H; this.D = []; this.G = []; this.reachable = true;
    for (let s = 0; s < S; s++) {
      const p = this.passable(this.openSet(s)), st = this.v.stages[s];
      const D = this.bfs(p, st[1], st[2]); this.D.push(D); this.G.push(this.gradient(D, p));
    }
    // is the chain still solvable from the start?
    let prev = this.v.start; this.reachable = true;
    for (let s = 0; s < S; s++) { if (this.D[s][prev[1] * this.W + prev[0]] === Infinity) { this.reachable = false; break; } prev = [this.v.stages[s][1], this.v.stages[s][2]]; }
  }
  cartCell(c, t) { const p = c.path, L = p.length, M = Math.max(1, 2 * (L - 1)), k = (Math.floor(t / c.period) + c.phase) % M; return p[k < L ? k : M - k]; }
  addBoulder(x, y) { const i = y * this.W + x; if (this.wall[i] || this.water[i] || this.door[i] >= 0) return false; for (const st of this.v.stages) if (st[1] === x && st[2] === y) return false; this.wall[i] = 1; this.edits = (this.edits || 0) + 1; return true; }
  addPond(x, y) { const i = y * this.W + x; if (this.wall[i] || this.water[i] || this.door[i] >= 0) return false; for (const st of this.v.stages) if (st[1] === x && st[2] === y) return false; this.water[i] = 1; this.edits = (this.edits || 0) + 1; return true; }
  addCart(a, b) {
    const dx = b[0] - a[0], dy = b[1] - a[1], horiz = Math.abs(dx) >= Math.abs(dy), L = horiz ? Math.abs(dx) : Math.abs(dy);
    if (L < 4) return false; const path = [];
    for (let i = 0; i <= L; i++) path.push(horiz ? [a[0] + Math.sign(dx) * i, a[1]] : [a[0], a[1] + Math.sign(dy) * i]);
    if (path.some(([x, y]) => this.wall[y * this.W + x] || this.water[y * this.W + x])) return false;
    this.carts.push({ path, period: 3, phase: 0, kind: "cart", cell: -1, user: true }); return true;
  }
}

/* ------------------------------------------------------------ a population on a world */
class Sim {
  /* groups: [{genome:Float32Array|Array, n, id}] ; opts: {steps, seed} */
  constructor(world, groups, opts = {}) {
    this.w = world; const W = world.W, H = world.H, HW = W * H;
    this.rng = mulberry(opts.seed ?? 1); this.maxSteps = opts.steps ?? 900; this.t = 0;
    this.n = groups.reduce((a, g) => a + g.n, 0);
    const n = this.n;
    this.x = new Float32Array(n); this.y = new Float32Array(n); this.alive = new Uint8Array(n).fill(1); this.stage = new Int32Array(n);
    this.done = new Uint8Array(n); this.doneT = new Int32Array(n).fill(-1); this.pas = new Uint8Array(n); this.cell = new Int32Array(n);
    this.group = new Int16Array(n); this.G = []; this.deathT = new Int32Array(n).fill(-1);
    this.inp = new Float32Array(N_IN); this.hid = new Float32Array(N_HID); this.out = new Float32Array(2);
    this.cartObj = new Uint8Array(HW); this.cartIdx = new Int32Array(world.carts.length).fill(-1);
    this.groups = groups; let k = 0; const [sx, sy] = world.v.start;
    groups.forEach((g, gi) => { const gen = Float32Array.from(g.genome); for (let j = 0; j < g.n; j++, k++) {
      const cx = sx - 1 + Math.floor(this.rng() * 3), cy = sy - 1 + Math.floor(this.rng() * 3);
      this.x[k] = cx + 0.5; this.y[k] = cy + 0.5; this.cell[k] = cy * W + cx; this.group[k] = gi; this.G[k] = gen; } });
    this.moveCarts(0);
  }
  moveCarts(t) {
    const w = this.w, W = w.W;
    w.carts.forEach((c, i) => { const old = this.cartIdx[i]; if (old >= 0 && this.cartObj[old]) this.cartObj[old] = 0; const [x, y] = w.cartCell(c, t); this.cartIdx[i] = y * W + x; this.cartObj[y * W + x] = 1; });
  }
  /* 8 feelers x (wall, water, cart, door), quest arrow, pass token, bias: the 37 inputs the brain was evolved with */
  sense(i, inp) {
    const w = this.w, W = w.W, H = w.H, x = this.x[i], y = this.y[i];
    inp.fill(0);
    for (let d = 0; d < 8; d++) {
      const hit = [false, false, false, false];
      for (let j = 0; j < SAMPLES; j++) {
        const rt = 0.5 + 0.5 * j, px = Math.fround(x + DX[d] * rt), py = Math.fround(y + DY[d] * rt);
        if (px < 0 || py < 0 || px >= W || py >= H) break;
        const c = Math.min(H - 1, Math.max(0, py | 0)) * W + Math.min(W - 1, Math.max(0, px | 0));
        const vis = 1 - rt / RAY, wl = w.wall[c], dr = w.door[c] >= 0, cr = this.cartObj[c];
        if (wl && !hit[0]) { hit[0] = true; inp[d * 4] = vis; }
        if (w.water[c] && !hit[1]) { hit[1] = true; inp[d * 4 + 1] = vis; }
        if (cr && !wl && !dr && !hit[2]) { hit[2] = true; inp[d * 4 + 2] = vis; }
        if (dr && !wl && !hit[3]) { hit[3] = true; inp[d * 4 + 3] = vis; }
        if (wl || dr) break;                                   // solid: the ray stops here
      }
    }
    const s = Math.min(this.stage[i], w.S - 1), c = this.cell[i], D = w.D[s][c];
    inp[32] = w.G[s][c * 2]; inp[33] = w.G[s][c * 2 + 1]; inp[34] = D === Infinity ? 0 : 1 / (1 + D / 12);
    inp[35] = this.pas[i]; inp[36] = 1;
  }
  think(g, inp, hid, out) {
    let off = 0;
    for (let o = 0; o < N_HID; o++) { let s = g[off + N_IN * N_HID + o]; const r = off + o * N_IN; for (let k = 0; k < N_IN; k++) s += g[r + k] * inp[k]; hid[o] = Math.tanh(s); }
    off = N_HID * (N_IN + 1);
    for (let o = 0; o < 2; o++) { let s = g[off + N_HID * 2 + o]; const r = off + o * N_HID; for (let k = 0; k < N_HID; k++) s += g[r + k] * hid[k]; out[o] = Math.tanh(s); }
  }
  blocked(nx, ny, i) {
    const w = this.w;
    if (nx < 0.1 || ny < 0.1 || nx >= w.W - 0.1 || ny >= w.H - 0.1) return true;
    const c = (ny | 0) * w.W + (nx | 0);
    if (w.wall[c]) return true;
    return w.door[c] >= 0 && !this.pas[i];
  }
  /* advance one step; `watch` is an agent index whose inputs/hidden/outputs are left in this.inp/hid/out */
  step(watch = -1) {
    const w = this.w, W = w.W, n = this.n, v = w.v;
    for (let i = 0; i < n; i++) {
      if (!this.alive[i]) continue;
      const inp = i === watch ? this.inp : (this._tmp = this._tmp || new Float32Array(N_IN)), hid = i === watch ? this.hid : (this._th = this._th || new Float32Array(N_HID)), out = i === watch ? this.out : (this._to = this._to || new Float32Array(2));
      this.sense(i, inp); this.think(this.G[i], inp, hid, out);
      const vx = Math.fround(out[0] * SPEED), vy = Math.fround(out[1] * SPEED);
      const nx = Math.fround(this.x[i] + vx); if (!this.blocked(nx, this.y[i], i)) this.x[i] = nx;
      const ny = Math.fround(this.y[i] + vy); if (!this.blocked(this.x[i], ny, i)) this.y[i] = ny;
      const c = (this.y[i] | 0) * W + (this.x[i] | 0);
      if (c !== this.cell[i]) { this.cell[i] = c; if (w.water[c] || this.cartObj[c]) { this.alive[i] = 0; this.deathT[i] = this.t; } }
    }
    // the quest layer: carts move, carts kill, stages advance, the pass token follows the stage
    this.moveCarts(this.t + 1);
    for (let i = 0; i < n; i++) if (this.alive[i] && this.cartObj[this.cell[i]]) { this.alive[i] = 0; this.deathT[i] = this.t; }
    for (let i = 0; i < n; i++) {
      if (!this.alive[i] || this.done[i]) continue;
      const s = Math.min(this.stage[i], w.S - 1), st = v.stages[s];
      if (Math.hypot(this.x[i] - (st[1] + 0.5), this.y[i] - (st[2] + 0.5)) < REACH) this.stage[i]++;
      if (this.stage[i] >= w.S) { this.done[i] = 1; this.doneT[i] = this.t; continue; }
      this.pas[i] = v.stages[this.stage[i]][0] === 2 ? 1 : 0;
    }
    this.t++;
  }
  get finished() { return this.done.reduce((a, b) => a + b, 0); }
  get running() { return this.t < this.maxSteps && this.alive.some((a, i) => a && !this.done[i]); }
}

/* headless run of one population on one village: the number the benchmark reports */
function runVillage(world, genome, n = 40, steps = 900, seed = 1) {
  const sim = new Sim(world, [{ genome, n }], { steps, seed });
  while (sim.running) sim.step();
  let prog = 0; for (let i = 0; i < n; i++) prog += Math.min(sim.stage[i], world.S) / world.S;
  return { done: sim.finished / n, progress: prog / n };
}

if (typeof module !== "undefined") module.exports = { K, World, Sim, runVillage, mulberry };
