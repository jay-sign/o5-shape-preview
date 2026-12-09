// The eight voting rules in plain JavaScript, a line-for-line port of kits/voting/systems.py (one election at a time).
// U is a Float64Array of V*C honest utilities (row = voter). tb: C tie-break numbers in [0,1). u: V numbers in [0,1) that decide
// who votes tactically (voter v is tactical when u[v] < share). Tactical voters read an honest first-choice poll (no noise here).
const VOTING = (() => {
  const BIG = 1e9, LEV = 5;
  const SYSTEMS = ["plurality", "runoff", "irv", "borda", "approval", "score", "star", "condorcet"];
  const rint = (x) => { const f = Math.floor(x), d = x - f; return d < 0.5 ? f : d > 0.5 ? f + 1 : (f % 2 === 0 ? f : f + 1); };
  const argmax = (a) => { let b = 0; for (let i = 1; i < a.length; i++) if (a[i] > a[b]) b = i; return b; };
  const pick = (tot, tb) => { let b = 0, bv = -Infinity; for (let c = 0; c < tot.length; c++) { const v = tot[c] + 0.5 * tb[c]; if (v > bv) { bv = v; b = c; } } return b; };
  const firstChoice = (P, V, C, mask) => { const f = new Int32Array(V); for (let v = 0; v < V; v++) { let b = -1, bv = -Infinity; for (let c = 0; c < C; c++) { if (mask && !mask[c]) continue; const x = P[v * C + c]; if (x > bv) { bv = x; b = c; } } f[v] = b; } return f; };
  const tally = (f, C) => { const t = new Array(C).fill(0); for (const c of f) t[c]++; return t; };

  function front(U, V, C) {                        // poll leaders, best first: most first choices, ties to the lower index
    const t = tally(firstChoice(U, V, C), C);
    return [...Array(C).keys()].sort((a, b) => t[b] - t[a] || a - b).slice(0, Math.min(3, C));
  }
  const uRow = (U, v, C, ids) => ids.map((c) => U[v * C + c]);

  function compromise(U, V, C, fr, strat, k) {
    const P = Float64Array.from(U), ids = fr.slice(0, k);
    for (let v = 0; v < V; v++) if (strat[v]) { let best = ids[0]; for (const c of ids) if (U[v * C + c] > U[v * C + best]) best = c; P[v * C + best] += BIG; }
    return P;
  }
  function bury(U, V, C, fr, strat) {
    const P = Float64Array.from(U);
    for (let v = 0; v < V; v++) if (strat[v]) { const [a, b] = fr; const r = U[v * C + a] <= U[v * C + b] ? a : b; P[v * C + r] -= BIG; }
    return P;
  }
  function honestScores(U, V, C) {
    const S = new Float64Array(V * C);
    for (let v = 0; v < V; v++) { let lo = Infinity, hi = -Infinity; for (let c = 0; c < C; c++) { const x = U[v * C + c]; if (x < lo) lo = x; if (x > hi) hi = x; } for (let c = 0; c < C; c++) S[v * C + c] = rint(LEV * (U[v * C + c] - lo) / (hi - lo + 1e-12)); }
    return S;
  }
  function honestApproval(U, V, C) {
    const A = new Uint8Array(V * C);
    for (let v = 0; v < V; v++) { let m = 0; for (let c = 0; c < C; c++) m += U[v * C + c]; m /= C; for (let c = 0; c < C; c++) A[v * C + c] = U[v * C + c] > m ? 1 : 0; }
    return A;
  }
  function midApproval(U, V, C, fr) {
    const A = new Uint8Array(V * C);
    for (let v = 0; v < V; v++) { const m = (U[v * C + fr[0]] + U[v * C + fr[1]]) / 2; for (let c = 0; c < C; c++) A[v * C + c] = U[v * C + c] >= m ? 1 : 0; }
    return A;
  }
  function scoreBallots(U, V, C, fr, strat) {
    const H = honestScores(U, V, C), M = midApproval(U, V, C, fr);
    for (let v = 0; v < V; v++) if (strat[v]) for (let c = 0; c < C; c++) H[v * C + c] = LEV * M[v * C + c];
    return H;
  }
  function approvalBallots(U, V, C, fr, strat) {
    const H = honestApproval(U, V, C), M = midApproval(U, V, C, fr);
    for (let v = 0; v < V; v++) if (strat[v]) for (let c = 0; c < C; c++) H[v * C + c] = M[v * C + c];
    return H;
  }
  const colSums = (B, V, C) => { const t = new Array(C).fill(0); for (let v = 0; v < V; v++) for (let c = 0; c < C; c++) t[c] += B[v * C + c]; return t; };
  const topTwo = (tot, tb) => { const o = [...Array(tot.length).keys()].sort((a, b) => (tot[b] + 0.5 * tb[b]) - (tot[a] + 0.5 * tb[a])); return [o[0], o[1]]; };

  function pairwise(P, V, C) {
    const d = Array.from({ length: C }, () => new Array(C).fill(0));
    for (let v = 0; v < V; v++) for (let i = 0; i < C; i++) for (let j = 0; j < C; j++) if (P[v * C + i] > P[v * C + j]) d[i][j]++;
    return d;
  }
  function schulze(d, C, tb) {
    const p = d.map((r, i) => r.map((x, j) => (x > d[j][i] ? x : 0)));
    for (let k = 0; k < C; k++) for (let i = 0; i < C; i++) for (let j = 0; j < C; j++) p[i][j] = Math.max(p[i][j], Math.min(p[i][k], p[k][j]));
    let best = -1, bv = -1;
    for (let i = 0; i < C; i++) { let ok = true; for (let j = 0; j < C; j++) if (j !== i && p[i][j] < p[j][i]) ok = false; if (ok && tb[i] > bv) { bv = tb[i]; best = i; } }
    return best;
  }
  function condorcet(d, C) {                        // Condorcet winner / loser indices, -1 when there is none
    let cw = -1, cl = -1;
    for (let i = 0; i < C; i++) { let w = true, l = true; for (let j = 0; j < C; j++) if (j !== i) { if (!(d[i][j] > d[j][i])) w = false; if (!(d[j][i] > d[i][j])) l = false; } if (w) cw = i; if (l) cl = i; }
    return { cw, cl };
  }

  function winners(U, V, C, tb, u, share) {
    const strat = new Uint8Array(V); for (let v = 0; v < V; v++) strat[v] = u[v] < share ? 1 : 0;
    const fr = front(U, V, C), out = {};
    let P = compromise(U, V, C, fr, strat, 2);
    out.plurality = pick(tally(firstChoice(P, V, C), C), tb);

    P = compromise(U, V, C, fr, strat, 3);
    { const c1 = tally(firstChoice(P, V, C), C), [a, b] = topTwo(c1, tb); let na = 0, nb = 0;
      for (let v = 0; v < V; v++) { const x = U[v * C + a], y = U[v * C + b]; if (x > y) na++; else if (y > x) nb++; }
      out.runoff = na > nb ? a : nb > na ? b : (tb[a] >= tb[b] ? a : b); }

    { const act = new Array(C).fill(true);
      for (let r = 0; r < C - 1; r++) { const t = tally(firstChoice(P, V, C, act), C); let lo = -1, lv = Infinity;
        for (let c = 0; c < C; c++) if (act[c]) { const x = t[c] + 0.5 * tb[c]; if (x < lv) { lv = x; lo = c; } } act[lo] = false; }
      out.irv = act.indexOf(true); }

    P = bury(U, V, C, fr, strat);
    { const t = new Array(C).fill(0);
      for (let v = 0; v < V; v++) for (let c = 0; c < C; c++) { let pts = 0; for (let j = 0; j < C; j++) if (P[v * C + j] < P[v * C + c]) pts++; t[c] += pts; }
      out.borda = pick(t, tb);
      out.condorcet = schulze(pairwise(P, V, C), C, tb); }

    out.approval = pick(colSums(approvalBallots(U, V, C, fr, strat), V, C), tb);
    const S = scoreBallots(U, V, C, fr, strat), tot = colSums(S, V, C);
    out.score = pick(tot, tb);
    { const [a, b] = topTwo(tot, tb); let pa = 0, pb = 0;
      for (let v = 0; v < V; v++) { const x = S[v * C + a], y = S[v * C + b]; if (x > y) pa++; else if (y > x) pb++; }
      out.star = pb > pa ? b : a; }
    return out;
  }

  function summary(U, V, C) {                       // honest facts about the electorate: happiest candidate, Condorcet winner/loser
    const ubar = new Array(C).fill(0); for (let v = 0; v < V; v++) for (let c = 0; c < C; c++) ubar[c] += U[v * C + c] / V;
    const { cw, cl } = condorcet(pairwise(U, V, C), C);
    const mean = ubar.reduce((a, b) => a + b, 0) / C;
    return { ubar, best: argmax(ubar), mean, cw, cl };
  }
  return { SYSTEMS, winners, summary, front, honestScores, honestApproval };
})();
if (typeof module !== "undefined") module.exports = VOTING;
