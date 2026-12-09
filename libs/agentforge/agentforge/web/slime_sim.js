/* Soft-body slime physics. Mirrors slime_core.c operation for operation (IEEE doubles, no libm), so a genome replays exactly as it was evolved. */
function SlimeSim(spec, P, table, sdf) {
  const [GX, GY, GZ] = spec.dims, pn = P.PN, dt = P.DT, S = P.S, m = P.M, g = P.G, rad = P.RAD;
  const types = spec.t, phases = spec.ph, steps = P.STEPS, rec = P.REC;
  const idx = new Int32Array(GX * GY * GZ).fill(-1);
  let np = 0;
  for (let i = 0; i < GX; i++) for (let j = 0; j < GY; j++) for (let k = 0; k < GZ; k++) { const c = (i * GY + j) * GZ + k; if (types[c] > 0) idx[c] = np++; }
  const pos = new Float64Array(np * 3), vel = new Float64Array(np * 3), f = new Float64Array(np * 3), ty = new Int32Array(np), ph = new Int32Array(np), act = new Float64Array(np);
  const maxs = np * 13, sa = new Int32Array(maxs), sb = new Int32Array(maxs), sk = new Float64Array(maxs), sl = new Float64Array(maxs);
  let ns = 0; const kf = [0.0, 1.0, P.KBONE, P.KMUS]; let minx = 1e30;
  for (let i = 0; i < GX; i++) for (let j = 0; j < GY; j++) for (let k = 0; k < GZ; k++) {
    const c = (i * GY + j) * GZ + k, p = idx[c]; if (p < 0) continue;
    pos[p * 3] = i * S; pos[p * 3 + 1] = (j - (GY - 1) * 0.5) * S; pos[p * 3 + 2] = k * S; ty[p] = types[c]; ph[p] = phases[c]; if (pos[p * 3] < minx) minx = pos[p * 3];
  }
  for (let i = 0; i < GX; i++) for (let j = 0; j < GY; j++) for (let k = 0; k < GZ; k++) {
    const c = (i * GY + j) * GZ + k, p = idx[c]; if (p < 0) continue;
    for (let di = -1; di <= 1; di++) for (let dj = -1; dj <= 1; dj++) for (let dk = -1; dk <= 1; dk++) {
      if (di < 0 || (di === 0 && (dj < 0 || (dj === 0 && dk <= 0)))) continue;
      const a = i + di, b = j + dj, d = k + dk; if (a < 0 || a >= GX || b < 0 || b >= GY || d < 0 || d >= GZ) continue;
      const q = idx[(a * GY + b) * GZ + d]; if (q < 0) continue;
      const l2 = di * di + dj * dj + dk * dk;
      sa[ns] = p; sb[ns] = q; sl[ns] = S * Math.sqrt(l2); sk[ns] = P.K * 0.5 * (kf[ty[p]] + kf[ty[q]]) / (l2 > 1.5 ? (l2 > 2.5 ? 3.0 : 2.0) : 1.0); ns++;
    }
  }
  const x0 = P.X0; let zmin = 1e30;
  const X0 = P.SX0, Z0 = P.Z0, RES = P.RES, NX = P.NX | 0, NZ = P.NZ | 0;
  for (let p = 0; p < np; p++) pos[p * 3] += x0 - minx;
  for (let p = 0; p < np; p++) if (pos[p * 3 + 2] < zmin) zmin = pos[p * 3 + 2];
  for (let p = 0; p < np; p++) pos[p * 3 + 2] += rad + 0.004 - zmin;
  const C = P.C, KG = P.KG, CG = P.CG, MU = P.MU, KFR = P.KF, YW = P.YW, KY = P.KY, AMP = spec.amp, FREQ = spec.hz, DRAG = P.DRAG, finishX = P.FINISH, stuckN = P.STUCK | 0, stuckD = P.STUCKD;
  let mark = -1e30, cs0 = 0; for (let p = 0; p < np; p++) cs0 += pos[p * 3]; cs0 /= np;
  const sim = { np, pos, vel, s: 0, best: -1e30, laststep: 0, finished: false, done: false, time: 0, cs0, steps, rec, minz: 1e30, cx: cs0, cz: 0, act, ty, idx, GX, GY, GZ };
  sim.step = function () {
    const s = sim.s, t = s * dt, ph0 = Math.floor(t * FREQ * pn);
    for (let p = 0; p < np; p++) act[p] = ty[p] === 3 ? table[(ph[p] + ph0) % pn] : 0.0;
    for (let p = 0; p < np; p++) { f[p * 3] = 0; f[p * 3 + 1] = 0; f[p * 3 + 2] = -m * g; }
    for (let e = 0; e < ns; e++) {
      const p = sa[e], q = sb[e];
      const dx = pos[q * 3] - pos[p * 3], dy = pos[q * 3 + 1] - pos[p * 3 + 1], dz = pos[q * 3 + 2] - pos[p * 3 + 2];
      const l = Math.sqrt(dx * dx + dy * dy + dz * dz); if (l < 1e-12) continue;
      const rest = sl[e] * (1.0 + AMP * 0.5 * (act[p] + act[q]));
      const ux = dx / l, uy = dy / l, uz = dz / l;
      const rv = (vel[q * 3] - vel[p * 3]) * ux + (vel[q * 3 + 1] - vel[p * 3 + 1]) * uy + (vel[q * 3 + 2] - vel[p * 3 + 2]) * uz;
      const F = sk[e] * (l - rest) + C * rv;
      f[p * 3] += F * ux; f[p * 3 + 1] += F * uy; f[p * 3 + 2] += F * uz;
      f[q * 3] -= F * ux; f[q * 3 + 1] -= F * uy; f[q * 3 + 2] -= F * uz;
    }
    for (let p = 0; p < np; p++) {
      const x = pos[p * 3], y = pos[p * 3 + 1], z = pos[p * 3 + 2], vx = vel[p * 3], vy = vel[p * 3 + 1], vz = vel[p * 3 + 2];
      const fx = (x - X0) / RES, fz = (z - Z0) / RES;
      if (fx >= 0 && fz >= 0 && fx < NX - 1 && fz < NZ - 1) {
        const ix = Math.floor(fx), iz = Math.floor(fz), tx = fx - ix, tz = fz - iz;
        const d00 = sdf[ix * NZ + iz], d01 = sdf[ix * NZ + iz + 1], d10 = sdf[(ix + 1) * NZ + iz], d11 = sdf[(ix + 1) * NZ + iz + 1];
        const d = ((d00 * (1 - tz) + d01 * tz) * (1 - tx) + (d10 * (1 - tz) + d11 * tz) * tx) * 0.0005;
        const gx = ((d10 * (1 - tz) + d11 * tz) - (d00 * (1 - tz) + d01 * tz)) * 0.0005 / RES;
        const gz = ((d01 * (1 - tx) + d11 * tx) - (d00 * (1 - tx) + d10 * tx)) * 0.0005 / RES;
        const gl = Math.sqrt(gx * gx + gz * gz); let nx, nz;
        if (gl < 1e-9) { nx = 0; nz = 1; } else { nx = gx / gl; nz = gz / gl; }
        const pen = rad - d;
        if (pen > 0) {
          const vn = vx * nx + vz * nz; let Fn = KG * pen - CG * vn; if (Fn < 0) Fn = 0;
          f[p * 3] += Fn * nx; f[p * 3 + 2] += Fn * nz;
          const tvx = vx - vn * nx, tvz = vz - vn * nz, lim = MU * Fn;
          let sx = -KFR * tvx, sz = -KFR * tvz, sy = -KFR * vy;
          const sm = Math.sqrt(sx * sx + sy * sy + sz * sz);
          if (sm > lim && sm > 0) { const r = lim / sm; sx *= r; sy *= r; sz *= r; }
          f[p * 3] += sx; f[p * 3 + 1] += sy; f[p * 3 + 2] += sz;
        }
      }
      const ay = y < 0 ? -y : y;
      if (ay > YW) { const pen = ay - YW, sgn = y < 0 ? 1.0 : -1.0; f[p * 3 + 1] += sgn * (KY * pen); }
    }
    let cx = 0, cz = 0; const dk = 1.0 - DRAG * dt;
    for (let p = 0; p < np; p++) {
      const ax = f[p * 3] / m, ay2 = f[p * 3 + 1] / m, az = f[p * 3 + 2] / m;
      vel[p * 3] = (vel[p * 3] + ax * dt) * dk; vel[p * 3 + 1] = (vel[p * 3 + 1] + ay2 * dt) * dk; vel[p * 3 + 2] = (vel[p * 3 + 2] + az * dt) * dk;
      pos[p * 3] += vel[p * 3] * dt; pos[p * 3 + 1] += vel[p * 3 + 1] * dt; pos[p * 3 + 2] += vel[p * 3 + 2] * dt;
      cx += pos[p * 3]; cz += pos[p * 3 + 2];
    }
    cx /= np; cz /= np; sim.cx = cx; sim.cz = cz;
    if (!(cx === cx) || !(cz === cz) || cx > 1e4 || cx < -1e4) { sim.done = true; sim.time = s * dt; return; }
    if (cz < sim.minz) sim.minz = cz;
    if (cx > sim.best) sim.best = cx;
    if (cx > mark + stuckD) { mark = cx; sim.laststep = s; }
    sim.s = s + 1;
    if (sim.best >= finishX) { sim.finished = true; sim.done = true; sim.time = sim.s * dt; return; }
    if (s - sim.laststep > stuckN) { sim.done = true; sim.time = sim.s * dt; return; }
    if (cz < -3.0) { sim.done = true; sim.time = sim.s * dt; return; }
    if (sim.s >= steps) { sim.done = true; sim.time = sim.s * dt; }
  };
  return sim;
}
if (typeof module !== "undefined") module.exports = { SlimeSim };
