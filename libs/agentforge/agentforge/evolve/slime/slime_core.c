/* Soft-body "slime" simulator: a lattice of cells joined by springs, muscle cells breathe on a phase table.
 * Pure IEEE double arithmetic and sqrt only (no libm sin/cos), so slime_sim.js reproduces it bit for bit. */
#include <math.h>
#include <stdlib.h>
#include <string.h>

enum { P_DT, P_STEPS, P_REC, P_AMP, P_FREQ, P_S, P_M, P_K, P_C, P_G, P_RAD, P_KG, P_CG, P_MU, P_KF, P_YW, P_KY, P_PN,
       P_X0, P_Z0, P_RES, P_NX, P_NZ, P_FINISH, P_STUCK, P_STUCKD, P_DRAG, P_KBONE, P_KMUS, P_SX0, P_COUNT };

static inline double act_of(int type, int phase, long ph0, const double *table, int pn) {
  if (type != 3) return 0.0;
  return table[(phase + ph0) % pn];
}

/* types/phases: GX*GY*GZ arrays (x slowest). out: frames*np*3 doubles. res: [maxx, time, finished, frames, np, minz, ok] */
int simulate(const int *types, const int *phases, int GX, int GY, int GZ, const double *P, const double *table,
             const short *sdf, double *out, int maxframes, double *res) {
  const int pn = (int)P[P_PN];
  const double dt = P[P_DT], S = P[P_S], m = P[P_M], g = P[P_G], rad = P[P_RAD];
  const long steps = (long)P[P_STEPS];
  const int rec = (int)P[P_REC];
  int np = 0;
  int *idx = (int *)malloc(sizeof(int) * GX * GY * GZ);
  for (int i = 0; i < GX * GY * GZ; i++) idx[i] = -1;
  for (int i = 0; i < GX; i++) for (int j = 0; j < GY; j++) for (int k = 0; k < GZ; k++) {
    int c = (i * GY + j) * GZ + k;
    if (types[c] > 0) idx[c] = np++;
  }
  if (np == 0) { free(idx); return -1; }
  double *pos = (double *)malloc(sizeof(double) * np * 3), *vel = (double *)calloc(np * 3, sizeof(double)), *f = (double *)malloc(sizeof(double) * np * 3);
  int *ty = (int *)malloc(sizeof(int) * np), *ph = (int *)malloc(sizeof(int) * np);
  double *act = (double *)malloc(sizeof(double) * np);
  int maxs = np * 13;
  int *sa = (int *)malloc(sizeof(int) * maxs), *sb = (int *)malloc(sizeof(int) * maxs);
  double *sk = (double *)malloc(sizeof(double) * maxs), *sl = (double *)malloc(sizeof(double) * maxs);
  int ns = 0;
  double kf[4] = {0.0, 1.0, P[P_KBONE], P[P_KMUS]};
  double cx0 = 0, minx = 1e30;
  for (int i = 0; i < GX; i++) for (int j = 0; j < GY; j++) for (int k = 0; k < GZ; k++) {
    int c = (i * GY + j) * GZ + k, p = idx[c];
    if (p < 0) continue;
    pos[p * 3] = i * S; pos[p * 3 + 1] = (j - (GY - 1) * 0.5) * S; pos[p * 3 + 2] = k * S;
    ty[p] = types[c]; ph[p] = phases[c];
    if (pos[p * 3] < minx) minx = pos[p * 3];
  }
  for (int i = 0; i < GX; i++) for (int j = 0; j < GY; j++) for (int k = 0; k < GZ; k++) {
    int c = (i * GY + j) * GZ + k, p = idx[c];
    if (p < 0) continue;
    for (int di = -1; di <= 1; di++) for (int dj = -1; dj <= 1; dj++) for (int dk = -1; dk <= 1; dk++) {
      if (di < 0 || (di == 0 && (dj < 0 || (dj == 0 && dk <= 0)))) continue;
      int a = i + di, b = j + dj, d = k + dk;
      if (a < 0 || a >= GX || b < 0 || b >= GY || d < 0 || d >= GZ) continue;
      int q = idx[(a * GY + b) * GZ + d];
      if (q < 0) continue;
      double l2 = (double)(di * di + dj * dj + dk * dk);
      sa[ns] = p; sb[ns] = q; sl[ns] = S * sqrt(l2);
      sk[ns] = P[P_K] * 0.5 * (kf[ty[p]] + kf[ty[q]]) / (l2 > 1.5 ? (l2 > 2.5 ? 3.0 : 2.0) : 1.0);
      ns++;
    }
  }
  /* place the slime on the start pad */
  double x0 = P[P_X0], zmin = 1e30;
  const double X0 = P[P_SX0], Z0 = P[P_Z0], RES = P[P_RES];
  const int NX = (int)P[P_NX], NZ = (int)P[P_NZ];
  for (int p = 0; p < np; p++) pos[p * 3] += x0 - minx;
  /* drop height: the start pad is flat at z=0 */
  for (int p = 0; p < np; p++) if (pos[p * 3 + 2] < zmin) zmin = pos[p * 3 + 2];
  for (int p = 0; p < np; p++) pos[p * 3 + 2] += rad + 0.004 - zmin;
  const double K = P[P_K], C = P[P_C], KG = P[P_KG], CG = P[P_CG], MU = P[P_MU], KFR = P[P_KF], YW = P[P_YW], KY = P[P_KY], AMP = P[P_AMP], FREQ = P[P_FREQ];
  const double DRAG = P[P_DRAG], finishX = P[P_FINISH];
  const long stuckN = (long)P[P_STUCK];
  const double stuckD = P[P_STUCKD];
  (void)K;
  double cs0 = 0; for (int p = 0; p < np; p++) cs0 += pos[p * 3]; cs0 /= np;
  double best = -1e30, lastbest = 0, mark = -1e30;
  long laststep = 0;
  int frames = 0, finished = 0, ok = 1;
  double minz = 1e30, tend = 0;
  long s;
  for (s = 0; s < steps; s++) {
    double t = (double)s * dt;
    long ph0 = (long)floor(t * FREQ * (double)pn);
    for (int p = 0; p < np; p++) act[p] = act_of(ty[p], ph[p], ph0, table, pn);
    for (int p = 0; p < np; p++) { f[p * 3] = 0; f[p * 3 + 1] = 0; f[p * 3 + 2] = -m * g; }
    for (int e = 0; e < ns; e++) {
      int p = sa[e], q = sb[e];
      double dx = pos[q * 3] - pos[p * 3], dy = pos[q * 3 + 1] - pos[p * 3 + 1], dz = pos[q * 3 + 2] - pos[p * 3 + 2];
      double l = sqrt(dx * dx + dy * dy + dz * dz);
      if (l < 1e-12) continue;
      double rest = sl[e] * (1.0 + AMP * 0.5 * (act[p] + act[q]));
      double ux = dx / l, uy = dy / l, uz = dz / l;
      double rv = (vel[q * 3] - vel[p * 3]) * ux + (vel[q * 3 + 1] - vel[p * 3 + 1]) * uy + (vel[q * 3 + 2] - vel[p * 3 + 2]) * uz;
      double F = sk[e] * (l - rest) + C * rv;
      f[p * 3] += F * ux; f[p * 3 + 1] += F * uy; f[p * 3 + 2] += F * uz;
      f[q * 3] -= F * ux; f[q * 3 + 1] -= F * uy; f[q * 3 + 2] -= F * uz;
    }
    for (int p = 0; p < np; p++) {
      double x = pos[p * 3], y = pos[p * 3 + 1], z = pos[p * 3 + 2];
      double vx = vel[p * 3], vy = vel[p * 3 + 1], vz = vel[p * 3 + 2];
      /* terrain */
      double fx = (x - X0) / RES, fz = (z - Z0) / RES;
      if (fx >= 0 && fz >= 0 && fx < NX - 1 && fz < NZ - 1) {
        int ix = (int)floor(fx), iz = (int)floor(fz);
        double tx = fx - ix, tz = fz - iz;
        double d00 = sdf[ix * NZ + iz], d01 = sdf[ix * NZ + iz + 1], d10 = sdf[(ix + 1) * NZ + iz], d11 = sdf[(ix + 1) * NZ + iz + 1];
        double d = ((d00 * (1 - tz) + d01 * tz) * (1 - tx) + (d10 * (1 - tz) + d11 * tz) * tx) * 0.0005;
        double gx = ((d10 * (1 - tz) + d11 * tz) - (d00 * (1 - tz) + d01 * tz)) * 0.0005 / RES;
        double gz = ((d01 * (1 - tx) + d11 * tx) - (d00 * (1 - tx) + d10 * tx)) * 0.0005 / RES;
        double gl = sqrt(gx * gx + gz * gz), nx, nz;
        if (gl < 1e-9) { nx = 0; nz = 1; } else { nx = gx / gl; nz = gz / gl; }
        double pen = rad - d;
        if (pen > 0) {
          double vn = vx * nx + vz * nz;
          double Fn = KG * pen - CG * vn;
          if (Fn < 0) Fn = 0;
          f[p * 3] += Fn * nx; f[p * 3 + 2] += Fn * nz;
          double tvx = vx - vn * nx, tvz = vz - vn * nz;       /* tangential velocity in the xz plane */
          double lim = MU * Fn;
          double sx = -KFR * tvx, sz = -KFR * tvz, sy = -KFR * vy;
          double sm = sqrt(sx * sx + sy * sy + sz * sz);
          if (sm > lim && sm > 0) { double r = lim / sm; sx *= r; sy *= r; sz *= r; }
          f[p * 3] += sx; f[p * 3 + 1] += sy; f[p * 3 + 2] += sz;
        }
      }
      double ay = y < 0 ? -y : y;
      if (ay > YW) { double pen = ay - YW; double sgn = y < 0 ? 1.0 : -1.0; f[p * 3 + 1] += sgn * (KY * pen); }
    }
    double cx = 0, cz = 0;
    for (int p = 0; p < np; p++) {
      double ax = f[p * 3] / m, ay2 = f[p * 3 + 1] / m, az = f[p * 3 + 2] / m;
      vel[p * 3] = (vel[p * 3] + ax * dt) * (1.0 - DRAG * dt); vel[p * 3 + 1] = (vel[p * 3 + 1] + ay2 * dt) * (1.0 - DRAG * dt); vel[p * 3 + 2] = (vel[p * 3 + 2] + az * dt) * (1.0 - DRAG * dt);
      pos[p * 3] += vel[p * 3] * dt; pos[p * 3 + 1] += vel[p * 3 + 1] * dt; pos[p * 3 + 2] += vel[p * 3 + 2] * dt;
      cx += pos[p * 3]; cz += pos[p * 3 + 2];
    }
    cx /= np; cz /= np;
    if (!(cx == cx) || !(cz == cz) || cx > 1e4 || cx < -1e4) { ok = 0; break; }
    if (cz < minz) minz = cz;
    if (cx > best) best = cx;
    if (cx > mark + stuckD) { mark = cx; laststep = s; }
    if (frames < maxframes && s % rec == 0) { memcpy(out + (size_t)frames * np * 3, pos, sizeof(double) * np * 3); frames++; }
    if (best >= finishX) { finished = 1; tend = (double)(s + 1) * dt; s++; break; }
    if (s - laststep > stuckN) { s++; break; }
    if (cz < -3.0) { s++; break; }
  }
  if (!finished) tend = (double)s * dt;
  res[0] = best; res[1] = tend; res[2] = finished; res[3] = frames; res[4] = np; res[5] = minz; res[6] = ok; res[7] = (double)ns; res[8] = cs0;
  (void)lastbest; (void)cx0;
  free(idx); free(pos); free(vel); free(f); free(ty); free(ph); free(act); free(sa); free(sb); free(sk); free(sl);
  return np;
}
