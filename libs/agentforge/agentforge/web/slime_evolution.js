"use strict";
(async function () {
const $ = s => document.querySelector(s);
const P = JSON.parse(document.getElementById("payload").textContent);
const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
const lerp = (a, b, t) => a + (b - a) * t;
const sstep = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
const hash = (a, b) => { const s = Math.sin(a * 127.1 + b * 311.7) * 43758.5453; return s - Math.floor(s); };
const vnoise = (x, y) => { const xi = Math.floor(x), yi = Math.floor(y), xf = x - xi, yf = y - yi, u = xf * xf * (3 - 2 * xf), v = yf * yf * (3 - 2 * yf);
  return lerp(lerp(hash(xi, yi), hash(xi + 1, yi), u), lerp(hash(xi, yi + 1), hash(xi + 1, yi + 1), u), v); };
const fbm = (x, y) => vnoise(x, y) * .55 + vnoise(x * 2.1, y * 2.1) * .3 + vnoise(x * 4.3, y * 4.3) * .15;
const store = { get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }, set(k, v) { try { localStorage.setItem(k, v); } catch (e) {} } };
const SPC = ["#3fd0b0", "#6f9bff", "#f2b640", "#f26f55", "#d65f9b"];
const SPN = P.species, NG = P.gens.length, PH = P.phys, REC = PH.REC, DT = PH.DT, FPS = 1 / (REC * DT), PN = PH.PN, TABLE = P.table;
const C = P.creatures, CL = P.course.length, FIN = P.course.finish;

async function gunzip(b64) {
  const bin = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
  return await new Response(new Blob([bin]).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer();
}
const HB = new Int16Array(await gunzip(P.course.h)), SDF = new Int16Array(await gunzip(P.sdf));
const HDX = P.course.dx, FLOOR = -1.1;
const hAt = x => { const f = clamp(x / HDX, 0, HB.length - 1.001), i = Math.floor(f); return Math.max(FLOOR, lerp(HB[i], HB[i + 1], f - i) / 1000); };

// ------------------------------------------------------------------ simulation workers: every slime replays exactly as evolved
const simSrc = SlimeSim.toString();
const workerSrc = simSrc + `
let ctx=null;
onmessage=e=>{const m=e.data;
 if(m.init){ctx={P:m.P,table:m.table,sdf:new Int16Array(m.sdf)};return;}
 const sim=SlimeSim(m.spec,ctx.P,ctx.table,ctx.sdf),frames=[Float32Array.from(sim.pos)],rec=ctx.P.REC;
 while(!sim.done){sim.step();if(sim.s%rec===0)frames.push(Float32Array.from(sim.pos));}
 frames.push(Float32Array.from(sim.pos));
 const n=sim.np*3,out=new Float32Array(frames.length*n);frames.forEach((f,i)=>out.set(f,i*n));
 postMessage({id:m.id,np:sim.np,nf:frames.length,frames:out.buffer,finished:sim.finished,progress:sim.best-sim.cs0,time:sim.time},[out.buffer]);};`;
const workerURL = URL.createObjectURL(new Blob([workerSrc], { type: "text/javascript" }));
const NW = clamp((navigator.hardwareConcurrency || 4) - 1, 2, 4);
const physP = Object.assign({}, PH), jobs = new Map(), queue = [], R = {}, workers = [];
for (let i = 0; i < NW; i++) {
  const w = new Worker(workerURL); w.busy = false; w.postMessage({ init: true, P: physP, table: TABLE, sdf: SDF.buffer.slice(0) });
  w.onmessage = e => { const m = e.data; w.busy = false; R[m.id] = { np: m.np, nf: m.nf, frames: new Float32Array(m.frames), finished: m.finished, progress: m.progress, time: m.time }; jobs.get(m.id).resolve(R[m.id]); pump(); };
  workers.push(w);
}
function specOf(id) { const c = C[id]; return { dims: P.dims, t: c.t, ph: c.ph, amp: c.amp, hz: c.hz }; }
function pump() { for (const w of workers) { if (w.busy || !queue.length) continue; const id = queue.shift(); w.busy = true; w.postMessage({ id, spec: specOf(id) }); } }
function want(id, front) {
  if (R[id]) return Promise.resolve(R[id]);
  let j = jobs.get(id);
  if (!j) { j = {}; j.promise = new Promise(r => { j.resolve = r; }); jobs.set(id, j); if (front) queue.unshift(id); else queue.push(id); pump(); }
  else if (front) { const k = queue.indexOf(id); if (k > 0) { queue.splice(k, 1); queue.unshift(id); } }
  return j.promise;
}
const ensure = (g, front = true) => Promise.all(gids(g).slice().reverse().map(id => want(id, front)));
// per-particle metadata in the same order the simulator numbers them
function meta(id) {
  const c = C[id], [GX, GY, GZ] = P.dims, ty = [], ph = [], rest = [];
  let minx = 1e9;
  for (let i = 0; i < GX; i++) for (let j = 0; j < GY; j++) for (let k = 0; k < GZ; k++) { const q = (i * GY + j) * GZ + k; if (c.t[q] > 0) { ty.push(c.t[q]); ph.push(c.ph[q]); rest.push([i * PH.S, (j - (GY - 1) * .5) * PH.S, k * PH.S]); minx = Math.min(minx, i * PH.S); } }
  return { ty: Int8Array.from(ty), ph: Int32Array.from(ph), rest, np: ty.length };
}

// ------------------------------------------------------------------ renderer and scene
if (THREE.ColorManagement) THREE.ColorManagement.legacyMode = false;
const canvas = $("#gl");
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
renderer.outputEncoding = THREE.sRGBEncoding; renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(38, 1, 0.05, 400);
const W = new THREE.Group(); W.rotation.x = -Math.PI / 2; scene.add(W);          // physics coordinates: x forward, y left, z up
const col = h => new THREE.Color(h);
const TH = {
  day: { skyTop: "#6aa0c8", skyMid: "#f3dcb4", skyLow: "#f8c995", fog: "#efd2a8", sun: "#ffd9a3", sunI: 2.1, hemiSky: "#cfe3f2", hemiGround: "#b59a73", hemiI: .75, exp: .88, base: "#8aa467", glow: .55 },
  night: { skyTop: "#050818", skyMid: "#141d44", skyLow: "#2f3768", fog: "#141b3a", sun: "#8ea8ff", sunI: 1.1, hemiSky: "#3b4a86", hemiGround: "#1a1d33", hemiI: .8, exp: 1.05, base: "#16233a", glow: 2.6 }
};
const skyMat = new THREE.ShaderMaterial({ side: THREE.BackSide, depthWrite: false, fog: false, uniforms: { t: { value: col("#000") }, m: { value: col("#000") }, l: { value: col("#000") } },
  vertexShader: "varying vec3 p;void main(){p=normalize(position);gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0);}",
  fragmentShader: "uniform vec3 t,m,l;varying vec3 p;void main(){float h=clamp(p.y,-0.1,1.0);vec3 c=mix(l,m,smoothstep(-0.05,0.25,h));c=mix(c,t,smoothstep(0.2,0.85,h));gl_FragColor=vec4(c,1.0);}" });
const sky = new THREE.Mesh(new THREE.SphereGeometry(300, 24, 16), skyMat); sky.renderOrder = -10; scene.add(sky);
const hemi = new THREE.HemisphereLight(0xffffff, 0x887755, .8); scene.add(hemi);
const sun = new THREE.DirectionalLight(0xffffff, 2.5); sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048);
const sc = sun.shadow.camera; sc.left = -6; sc.right = 6; sc.top = 5; sc.bottom = -5; sc.near = 1; sc.far = 40; sun.shadow.bias = -0.0003; sun.shadow.normalBias = 0.02;
scene.add(sun); scene.add(sun.target);
scene.fog = new THREE.FogExp2(0xefd2a8, 0.03);
const stars = (() => { const g = new THREE.BufferGeometry(), n = 800, p = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) { const a = Math.random() * 6.283, e = Math.random() * 1.2 + .08, r = 280; p[i * 3] = Math.cos(a) * Math.cos(e) * r; p[i * 3 + 1] = Math.sin(e) * r; p[i * 3 + 2] = Math.sin(a) * Math.cos(e) * r; }
  g.setAttribute("position", new THREE.BufferAttribute(p, 3)); const m = new THREE.Points(g, new THREE.PointsMaterial({ color: 0xffffff, size: 1.6, sizeAttenuation: false, transparent: true, opacity: 0, fog: false, depthWrite: false })); scene.add(m); return m; })();
const baseMat = new THREE.MeshStandardMaterial({ color: "#8aa467", roughness: 1 });
const glowU = { value: .75 };
let night = store.get("ev_theme") === "night" ? 1 : 0, nightTo = night, glowK = 0;
const glowMats = [];                                                         // materials whose emissive follows the theme (stalks, crystals)
function applyTheme(t) {
  const D = TH.day, N = TH.night, L = k => col(D[k]).lerp(col(N[k]), t);
  skyMat.uniforms.t.value.copy(L("skyTop")); skyMat.uniforms.m.value.copy(L("skyMid")); skyMat.uniforms.l.value.copy(L("skyLow"));
  scene.fog.color.copy(L("fog")); scene.fog.density = lerp(.026, .036, t);
  sun.color.copy(L("sun")); sun.intensity = lerp(D.sunI, N.sunI, t); hemi.color.copy(L("hemiSky")); hemi.groundColor.copy(L("hemiGround")); hemi.intensity = lerp(D.hemiI, N.hemiI, t);
  renderer.toneMappingExposure = lerp(D.exp, N.exp, t); stars.material.opacity = t; glowK = t; baseMat.color.copy(L("base")); glowU.value = lerp(D.glow, N.glow, t);
  glowMats.forEach(m => { m.emissiveIntensity = t * m.userData.k; });
  const dn = t > .5 ? "night" : "day"; if (document.documentElement.dataset.theme !== dn) document.documentElement.dataset.theme = dn;
  document.body.style.background = "#" + L("fog").getHexString();
}

// ------------------------------------------------------------------ the course
const ZC = { Meadow: "#86b062", Ripples: "#d9c28a", Stairs: "#bdb4a4", Trench: "#6b5f7a", Rubble: "#94867a", Climb: "#7c9a66", Ridges: "#7fb4c4", Cliff: "#8d7569", Finish: "#e6cd8a" };
const zones = P.course.zones.map(z => ({ n: z[0], a: z[1], b: z[2], c: col(ZC[z[0]] || "#b0a090") }));
function zoneColor(x, out) {
  out.setRGB(0, 0, 0); let ws = 0;
  for (const z of zones) { const w = sstep(z.a - .35, z.a + .15, x) * (1 - sstep(z.b - .15, z.b + .35, x)); out.r += z.c.r * w; out.g += z.c.g * w; out.b += z.c.b * w; ws += w; }
  if (ws < 1e-4) out.copy(zones[0].c); else out.multiplyScalar(1 / ws);
}
const LANE = 3.4, LANES = [0, .72, -.72, 1.44, -1.44, 2.16], NR = LANES.length, gids = g => P.gens[g].ids.slice(0, NR);
function sideH(x, y) {
  const a = Math.abs(y), s = sstep(LANE, LANE + 1.6, a), wall = Math.pow(Math.max(0, a - LANE - 7) / 9, 1.8) * 7;
  return hAt(x) * (1 - s) + s * (-.05 + fbm(x * .3 + 3, y * .3) * (.12 + .5 * sstep(LANE + 3, LANE + 9, a)) + wall + (hAt(x) > .1 ? hAt(x) * .5 * (1 - sstep(0, 4, a - LANE)) : 0));
}
(() => {
  const xs = []; for (let x = 0; x <= CL + .001; x += .02) xs.push(x);
  const ys = []; for (let y = -40; y < -LANE; y += 2) ys.push(y); for (let y = -LANE; y <= LANE + 1e-6; y += .2) ys.push(Math.round(y * 100) / 100); for (let y = LANE + 2; y <= 40; y += 2) ys.push(y);
  const nx = xs.length, ny = ys.length, pos = new Float32Array(nx * ny * 3), colr = new Float32Array(nx * ny * 3), idx = [];
  const c = new THREE.Color(), tmp = new THREE.Color();
  for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
    const x = xs[i], y = ys[j], k = (j * nx + i) * 3, z = sideH(x, y), a = Math.abs(y);
    pos[k] = x; pos[k + 1] = y; pos[k + 2] = z;
    zoneColor(x, c);
    const slope = Math.abs(sideH(x + .06, y) - sideH(x - .06, y)) / .12, lap = sideH(x + .12, y) + sideH(x - .12, y) - 2 * z;
    const rock = clamp(sstep(1.2, 4, slope) * .75 + sstep(LANE + 1, LANE + 5, a) * .5, 0, .85);
    tmp.setRGB(.42, .38, .37); c.lerp(tmp, rock);
    const grass = sstep(LANE, LANE + 1.5, a) * (1 - rock) * .55; tmp.set("#6f9058"); c.lerp(tmp, grass);
    const n = fbm(x * 3 + 1, y * 3) - .5, n2 = fbm(x * 11 + 9, y * 11) - .5;
    const lane = a < LANE - .3 ? ((Math.round((y + 3.2) / .8) % 2) ? .93 : 1.03) : 1;
    let shade = (1 + n * .24 + n2 * .14) * lane - clamp(lap * 5, 0, .35) + clamp(-lap * 2, 0, .12);
    if (z < -.1) shade *= .35 + .65 * clamp((z + 1.1) / 1.0, 0, 1);
    colr[k] = c.r * shade; colr[k + 1] = c.g * shade; colr[k + 2] = c.b * shade;
  }
  for (let j = 0; j < ny - 1; j++) for (let i = 0; i < nx - 1; i++) { const a = j * nx + i; idx.push(a, a + 1, a + nx, a + 1, a + nx + 1, a + nx); }
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.BufferAttribute(pos, 3)); g.setAttribute("color", new THREE.BufferAttribute(colr, 3)); g.setIndex(idx); g.computeVertexNormals();
  const m = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: .92, metalness: 0 })); m.receiveShadow = true; m.castShadow = true; W.add(m);
})();
{ const m = new THREE.Mesh(new THREE.PlaneGeometry(900, 900), baseMat); m.position.set(CL / 2, 0, -1.15); m.receiveShadow = true; W.add(m); }
for (const [x0, x1, c] of [[-30, 0.0, "#86b062"], [CL, CL + 30, "#e6cd8a"]]) {
  const m = new THREE.Mesh(new THREE.PlaneGeometry(x1 - x0, 80), new THREE.MeshStandardMaterial({ color: c, roughness: 1 })); m.position.set((x0 + x1) / 2, 0, hAt(x0 < 0 ? 0 : CL) - .01); m.receiveShadow = true; W.add(m);
}
// the wall behind the start
(() => { const g = new THREE.BoxGeometry(1.2, 9, 2.2, 6, 10, 4); const p = g.attributes.position;
  for (let i = 0; i < p.count; i++) { p.setX(i, p.getX(i) + (fbm(p.getY(i) * .8, p.getZ(i) * .8) - .5) * .35); p.setZ(i, p.getZ(i) + (fbm(p.getY(i) * .6 + 5, p.getX(i)) - .5) * .35); }
  g.computeVertexNormals(); const m = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ color: "#7c7068", roughness: 1, flatShading: true })); m.position.set(-.54, 0, 1.0); m.castShadow = m.receiveShadow = true; W.add(m); })();
const rng = (() => { let s = 4242; return () => (s = (s * 16807) % 2147483647) / 2147483647; })();
(() => {
  const d = new THREE.Object3D();
  const n = 220, im = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(1, 1), new THREE.MeshStandardMaterial({ roughness: .95, flatShading: true }), n);
  for (let i = 0; i < n; i++) {
    const x = rng() * CL, side = rng() < .5 ? -1 : 1, y = side * (LANE + (side < 0 ? 2.6 : 1.2) + Math.pow(rng(), 1.5) * 18), s = .12 + Math.pow(rng(), 3) * 1.4;
    d.position.set(x, y, sideH(x, y) + s * .25); d.scale.set(s * (.8 + rng() * .6), s * (.8 + rng() * .6), s * (.55 + rng() * .5)); d.rotation.set(rng() * 3, rng() * 3, rng() * 3); d.updateMatrix(); im.setMatrixAt(i, d.matrix);
    const t = .4 + rng() * .22; im.setColorAt(i, new THREE.Color(t, t * .97, t * .92));
  }
  im.castShadow = im.receiveShadow = true; W.add(im);
  // glowing crystals and stalks along both edges
  const cm = new THREE.MeshStandardMaterial({ color: "#9fe8ff", roughness: .15, metalness: .1, emissive: "#6fd8ff", emissiveIntensity: 0, transparent: true, opacity: .92 }); cm.userData.k = 2.2; glowMats.push(cm);
  const nc = 70, ci = new THREE.InstancedMesh(new THREE.OctahedronGeometry(1, 0), cm, nc);
  for (let i = 0; i < nc; i++) {
    const x = 1 + rng() * (CL - 2), side = rng() < .45 ? -1 : 1, y = side * (LANE + .5 + rng() * 5), s = .08 + rng() * .22, z = sideH(x, y);
    d.position.set(x, y, z + s * 1.2); d.scale.set(s * .55, s * .55, s * 1.7); d.rotation.set((rng() - .5) * .4, (rng() - .5) * .4, rng() * 6); d.updateMatrix(); ci.setMatrixAt(i, d.matrix);
    ci.setColorAt(i, new THREE.Color().setHSL(.5 + rng() * .2, .8, .72));
  }
  ci.castShadow = true; W.add(ci);
  const sm = new THREE.MeshStandardMaterial({ color: "#e9a8d0", roughness: .5, emissive: "#ff7fc4", emissiveIntensity: 0 }); sm.userData.k = 2.6; glowMats.push(sm);
  const ns = 90, stem = new THREE.CylinderGeometry(.012, .02, 1, 5).rotateX(Math.PI / 2).translate(0, 0, .5), bulb = new THREE.SphereGeometry(.05, 10, 8);
  const sI = new THREE.InstancedMesh(stem, new THREE.MeshStandardMaterial({ color: "#5d7a52", roughness: 1 }), ns), bI = new THREE.InstancedMesh(bulb, sm, ns);
  for (let i = 0; i < ns; i++) {
    const x = rng() * CL, side = rng() < .5 ? -1 : 1, y = side * (LANE + .4 + rng() * 7), h = .25 + rng() * .5, z = sideH(x, y);
    d.position.set(x, y, z); d.scale.set(1, 1, h); d.rotation.set(0, 0, 0); d.updateMatrix(); sI.setMatrixAt(i, d.matrix);
    d.position.set(x, y, z + h); d.scale.set(1, 1, 1); d.updateMatrix(); bI.setMatrixAt(i, d.matrix);
  }
  W.add(sI); W.add(bI);
  // far conifers give depth
  const nt = 70, cone = new THREE.ConeGeometry(.9, 2.6, 7).rotateX(Math.PI / 2), tm = new THREE.InstancedMesh(cone, new THREE.MeshStandardMaterial({ roughness: .9, flatShading: true }), nt * 2);
  for (let i = 0; i < nt; i++) {
    const x = rng() * (CL + 10) - 5, side = rng() < .5 ? -1 : 1, y = side * (LANE + 9 + rng() * 22), z = sideH(Math.min(x, CL), y), s = 1.1 + rng() * 2.2;
    for (let k = 0; k < 2; k++) { d.position.set(x, y, z + s * (1.0 + k * .9)); d.scale.set(s * (1.2 - k * .4), s * (1.2 - k * .4), s * (1.0 - k * .15)); d.rotation.set(0, 0, 0); d.updateMatrix(); tm.setMatrixAt(i * 2 + k, d.matrix); tm.setColorAt(i * 2 + k, new THREE.Color().setHSL(.34 + rng() * .06, .35, .22 + rng() * .1 + k * .04)); }
  }
  tm.castShadow = true; W.add(tm);
})();
function textSprite(txt) {
  const size = 128, cv = document.createElement("canvas"); cv.width = cv.height = size; const g = cv.getContext("2d");
  g.fillStyle = "rgba(255,248,232,.93)"; g.beginPath(); g.arc(64, 64, 61, 0, 7); g.fill();
  g.fillStyle = "#3a2d1c"; g.font = `600 ${size * .46}px "IBM Plex Mono",monospace`; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText(txt, 64, 67);
  const t = new THREE.CanvasTexture(cv); t.encoding = THREE.sRGBEncoding; return new THREE.Sprite(new THREE.SpriteMaterial({ map: t, depthWrite: false, transparent: true }));
}
for (let x = 2; x < CL - .5; x += 2) {
  const y = LANE + .15, z = sideH(x, y), post = new THREE.Mesh(new THREE.CylinderGeometry(.015, .018, .45, 8).rotateX(Math.PI / 2), new THREE.MeshStandardMaterial({ color: "#efe5d0", roughness: .7 }));
  post.position.set(x, y, z + .23); post.castShadow = true; W.add(post);
  const sp = textSprite(String(x)); sp.scale.set(.22, .22, 1); sp.position.set(x, y, z + .6); W.add(sp);
}
(() => { const m = new THREE.Mesh(new THREE.PlaneGeometry(.06, LANE * 1.7), new THREE.MeshBasicMaterial({ color: "#fff7e6", transparent: true, opacity: .7 })); m.position.set(.9, 0, .005); W.add(m); })();
const finish = new THREE.Group(); W.add(finish);
(() => {
  const gold = new THREE.MeshStandardMaterial({ color: "#f3c76a", emissive: "#f3a93a", emissiveIntensity: .5, roughness: .35, metalness: .4 });
  const z0 = hAt(FIN), Rr = LANE * .92;
  for (const s of [-1, 1]) { const p = new THREE.Mesh(new THREE.CylinderGeometry(.06, .08, 1.5, 12).rotateX(Math.PI / 2), gold); p.position.set(FIN, s * Rr, z0 + .75); p.castShadow = true; finish.add(p); }
  const arch = new THREE.Mesh(new THREE.TorusGeometry(Rr, .05, 10, 56, Math.PI), gold); arch.rotation.set(Math.PI / 2, 0, Math.PI / 2); arch.rotation.order = "XYZ"; arch.position.set(FIN, 0, z0 + 1.5); arch.castShadow = true; finish.add(arch);
  const rt = (() => { const c = document.createElement("canvas"); c.width = c.height = 256; const g = c.getContext("2d"), gr = g.createRadialGradient(128, 128, 10, 128, 128, 128); gr.addColorStop(0, "rgba(255,225,150,.9)"); gr.addColorStop(.5, "rgba(255,200,110,.25)"); gr.addColorStop(1, "rgba(255,190,100,0)"); g.fillStyle = gr; g.fillRect(0, 0, 256, 256); return new THREE.CanvasTexture(c); })();
  const glow = new THREE.Mesh(new THREE.PlaneGeometry(8, 8), new THREE.MeshBasicMaterial({ map: rt, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, opacity: .4 })); glow.position.set(FIN, 0, z0 + .03); finish.add(glow); finish.userData.glow = glow;
})();
const flagMat = new THREE.MeshStandardMaterial({ color: "#c4552f", roughness: .6, side: THREE.DoubleSide }), flags = [];
(() => {
  let best = 0;
  P.gens.forEach((g, gi) => { if (g.record > best + .3) { best = g.record; flags.push({ gen: gi, x: g.record + P.start }); } });
  flags.forEach(f => {
    const grp = new THREE.Group(), x = f.x, z = hAt(x), y = LANE * .98;
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(.01, .012, .45, 6).rotateX(Math.PI / 2), new THREE.MeshStandardMaterial({ color: "#fff2dc", roughness: .6 })); pole.position.set(x, y, z + .23); grp.add(pole);
    const cloth = new THREE.Mesh(new THREE.PlaneGeometry(.16, .1).rotateX(Math.PI / 2), flagMat); cloth.position.set(x + .08, y, z + .4); grp.add(cloth);
    grp.userData = { cloth }; W.add(grp); f.obj = grp;
  });
})();

// ------------------------------------------------------------------ the slime: gel skin over glowing cell nuclei, built from a metaball field
const SK = { R: .135, hg: .034, iso: .5, maxTri: 9000 };
const TETS = [[0, 5, 1, 6], [0, 1, 2, 6], [0, 2, 3, 6], [0, 3, 7, 6], [0, 7, 4, 6], [0, 4, 5, 6]];
const CORN = [[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]];
const CAP = 70 * 50 * 50;
const fD = new Float32Array(CAP), fG = new Float32Array(CAP), fB = new Float32Array(CAP);
const cv = new Float64Array(8), cn = new Int32Array(8), ci = new Int32Array(8), cj = new Int32Array(8), ck = new Int32Array(8);
function skinMaterial() {
  const m = new THREE.MeshPhysicalMaterial({ vertexColors: true, roughness: .28, metalness: 0, clearcoat: .6, clearcoatRoughness: .2, transparent: true, opacity: .9, depthWrite: false, side: THREE.FrontSide, emissive: "#000000" });
  m.onBeforeCompile = sh => {
    sh.uniforms.uGlow = glowU;
    sh.vertexShader = sh.vertexShader.replace("void main() {", "attribute float aGlow; varying float vGlow;\nvoid main() {").replace("#include <begin_vertex>", "#include <begin_vertex>\n vGlow = aGlow;");
    sh.fragmentShader = sh.fragmentShader.replace("void main() {", "uniform float uGlow; varying float vGlow;\nvoid main() {").replace("#include <emissivemap_fragment>", "#include <emissivemap_fragment>\n totalEmissiveRadiance += vColor.rgb * vGlow * uGlow;");
  };
  return m;
}
const nucGeo = new THREE.SphereGeometry(1, 10, 8);
class Body {
  constructor(id, opts = {}) {
    const mt = meta(id), s = C[id].s;
    this.id = id; this.mt = mt; this.np = mt.np; this.base = col(SPC[s]);
    const hsl = {}; this.base.getHSL(hsl); const j = hash(id, 7) - .5;
    this.base.setHSL((hsl.h + j * .04 + 1) % 1, clamp(hsl.s * (.95 + j * .2), 0, 1), clamp(hsl.l * (.78 + j * .1), .2, .6));
    this.deep = this.base.clone().multiplyScalar(.55); this.bone = this.base.clone().lerp(col("#ffffff"), .5);
    const g = new THREE.BufferGeometry(), mx = SK.maxTri * 3;
    this.pa = new Float32Array(mx * 3); this.na = new Float32Array(mx * 3); this.ca = new Float32Array(mx * 3); this.ga = new Float32Array(mx);
    g.setAttribute("position", new THREE.BufferAttribute(this.pa, 3).setUsage(THREE.DynamicDrawUsage)); g.setAttribute("normal", new THREE.BufferAttribute(this.na, 3).setUsage(THREE.DynamicDrawUsage));
    g.setAttribute("color", new THREE.BufferAttribute(this.ca, 3).setUsage(THREE.DynamicDrawUsage)); g.setAttribute("aGlow", new THREE.BufferAttribute(this.ga, 1).setUsage(THREE.DynamicDrawUsage));
    g.setDrawRange(0, 0);
    this.mat = skinMaterial(); this.mesh = new THREE.Mesh(g, this.mat); this.mesh.frustumCulled = false; this.mesh.castShadow = !opts.thumb; this.mesh.renderOrder = 2;
    this.nuc = new THREE.InstancedMesh(nucGeo, new THREE.MeshBasicMaterial({ fog: false }), this.np); this.nuc.frustumCulled = false; this.nuc.instanceMatrix.setUsage(THREE.DynamicDrawUsage); this.nuc.renderOrder = 1;
    this.nuc.setColorAt(0, this.base); this.group = new THREE.Group(); this.group.add(this.nuc); this.group.add(this.mesh);
    this.gp = new Float32Array(this.np); this.bp = new Float32Array(this.np); this.tmpM = new THREE.Matrix4(); this.tmpC = new THREE.Color();
    for (let p = 0; p < this.np; p++) this.bp[p] = mt.ty[p] === 2 ? 1 : 0;
  }
  dispose() { this.mesh.geometry.dispose(); this.mat.dispose(); this.nuc.material.dispose(); this.nuc.dispose(); }
  // pos: np*3 physics coordinates, act: np values in -1..1, vig: 0..1 how alive the slime is
  update(pos, act, vig, oy) {
    const np = this.np, mt = this.mt, S = SK, R = S.R, R2 = R * R;
    let mnx = 1e9, mny = 1e9, mnz = 1e9, mxx = -1e9, mxy = -1e9, mxz = -1e9;
    for (let p = 0; p < np; p++) { const x = pos[p * 3], y = pos[p * 3 + 1] + oy, z = pos[p * 3 + 2];
      if (x < mnx) mnx = x; if (x > mxx) mxx = x; if (y < mny) mny = y; if (y > mxy) mxy = y; if (z < mnz) mnz = z; if (z > mxz) mxz = z;
      this.gp[p] = mt.ty[p] === 3 ? (.5 + .5 * act[p]) * vig : .06 * vig; }
    let hg = S.hg, nx, ny, nz;
    for (;;) { nx = Math.ceil((mxx - mnx + 2 * R) / hg) + 3; ny = Math.ceil((mxy - mny + 2 * R) / hg) + 3; nz = Math.ceil((mxz - mnz + 2 * R) / hg) + 3; if (nx * ny * nz <= CAP) break; hg *= 1.2; }
    const ox = mnx - R - hg, oy0 = mny - R - hg, oz = mnz - R - hg, N = nx * ny * nz;
    fD.fill(0, 0, N); fG.fill(0, 0, N); fB.fill(0, 0, N);
    for (let p = 0; p < np; p++) {
      const x = pos[p * 3], y = pos[p * 3 + 1] + oy, z = pos[p * 3 + 2], g = this.gp[p], b = this.bp[p];
      const i0 = Math.max(0, Math.floor((x - R - ox) / hg)), i1 = Math.min(nx - 1, Math.ceil((x + R - ox) / hg)), j0 = Math.max(0, Math.floor((y - R - oy0) / hg)), j1 = Math.min(ny - 1, Math.ceil((y + R - oy0) / hg)), k0 = Math.max(0, Math.floor((z - R - oz) / hg)), k1 = Math.min(nz - 1, Math.ceil((z + R - oz) / hg));
      for (let i = i0; i <= i1; i++) { const ddx = ox + i * hg - x; for (let j = j0; j <= j1; j++) { const ddy = oy0 + j * hg - y, r2xy = ddx * ddx + ddy * ddy; if (r2xy >= R2) continue;
        for (let k = k0; k <= k1; k++) { const ddz = oz + k * hg - z, r2 = r2xy + ddz * ddz; if (r2 >= R2) continue; const u = 1 - r2 / R2, w = u * u * u, q = (i * ny + j) * nz + k; fD[q] += w; fG[q] += w * g; fB[q] += w * b; } } }
    }
    // surface by marching tetrahedra through every cell the isosurface crosses
    const pa = this.pa, na = this.na, ca = this.ca, ga = this.ga, iso = S.iso, bc = this.base, dc = this.deep, bn = this.bone;
    let nv = 0;
    const grad = (i, j, k, out) => {
      const a = i > 0 ? i - 1 : 0, b = i < nx - 1 ? i + 1 : nx - 1, c = j > 0 ? j - 1 : 0, d = j < ny - 1 ? j + 1 : ny - 1, e = k > 0 ? k - 1 : 0, f = k < nz - 1 ? k + 1 : nz - 1;
      out[0] = fD[(a * ny + j) * nz + k] - fD[(b * ny + j) * nz + k]; out[1] = fD[(i * ny + c) * nz + k] - fD[(i * ny + d) * nz + k]; out[2] = fD[(i * ny + j) * nz + e] - fD[(i * ny + j) * nz + f];
    };
    const ga0 = [0, 0, 0], gb0 = [0, 0, 0], ev = new Float32Array(3 * 6), evn = new Float32Array(3 * 6), evc = new Float32Array(3 * 6), evg = new Float32Array(6);
    const emit = (a, b, slot) => {                                   // vertex on the edge between corners a and b
      const va = cv[a], vb = cv[b], t = (iso - va) / (vb - va), o = slot * 3;
      ev[o] = ox + (ci[a] + (ci[b] - ci[a]) * t) * hg; ev[o + 1] = oy0 + (cj[a] + (cj[b] - cj[a]) * t) * hg; ev[o + 2] = oz + (ck[a] + (ck[b] - ck[a]) * t) * hg;
      grad(ci[a], cj[a], ck[a], ga0); grad(ci[b], cj[b], ck[b], gb0);
      let gx = ga0[0] + (gb0[0] - ga0[0]) * t, gy = ga0[1] + (gb0[1] - ga0[1]) * t, gz = ga0[2] + (gb0[2] - ga0[2]) * t; const gl = Math.hypot(gx, gy, gz) || 1;
      evn[o] = gx / gl; evn[o + 1] = gy / gl; evn[o + 2] = gz / gl;
      const da = Math.max(fD[cn[a]], 1e-4), db = Math.max(fD[cn[b]], 1e-4);
      const gl2 = lerp(fG[cn[a]] / da, fG[cn[b]] / db, t), bo = clamp(lerp(fB[cn[a]] / da, fB[cn[b]] / db, t), 0, 1), dep = clamp(lerp(da, db, t) - 0.4, 0, 1.6) / 1.6;
      evg[slot] = gl2;
      const k = 1 - bo, shade = .85 + .3 * (1 - dep);
      evc[o] = (bc.r * shade) * k + bn.r * bo; evc[o + 1] = (bc.g * shade) * k + bn.g * bo; evc[o + 2] = (bc.b * shade) * k + bn.b * bo;
    };
    const tri = (s0, s1, s2) => {
      if (nv + 3 > SK.maxTri * 3) return;
      const o0 = s0 * 3, o1 = s1 * 3, o2 = s2 * 3;
      const ux = ev[o1] - ev[o0], uy = ev[o1 + 1] - ev[o0 + 1], uz = ev[o1 + 2] - ev[o0 + 2], vx = ev[o2] - ev[o0], vy = ev[o2 + 1] - ev[o0 + 1], vz = ev[o2 + 2] - ev[o0 + 2];
      const fx = uy * vz - uz * vy, fy = uz * vx - ux * vz, fz = ux * vy - uy * vx;
      const dn = fx * (evn[o0] + evn[o1] + evn[o2]) + fy * (evn[o0 + 1] + evn[o1 + 1] + evn[o2 + 1]) + fz * (evn[o0 + 2] + evn[o1 + 2] + evn[o2 + 2]);
      const order = dn >= 0 ? [s0, s1, s2] : [s0, s2, s1];
      for (let q = 0; q < 3; q++) { const s = order[q], o = s * 3, w = nv * 3;
        pa[w] = ev[o]; pa[w + 1] = ev[o + 1]; pa[w + 2] = ev[o + 2]; na[w] = evn[o]; na[w + 1] = evn[o + 1]; na[w + 2] = evn[o + 2]; ca[w] = evc[o]; ca[w + 1] = evc[o + 1]; ca[w + 2] = evc[o + 2]; ga[nv] = evg[s]; nv++; }
    };
    for (let i = 0; i < nx - 1; i++) for (let j = 0; j < ny - 1; j++) for (let k = 0; k < nz - 1; k++) {
      let lo = 0, hi = 0;
      for (let c = 0; c < 8; c++) { const o = CORN[c], q = ((i + o[0]) * ny + (j + o[1])) * nz + (k + o[2]); cn[c] = q; cv[c] = fD[q]; ci[c] = i + o[0]; cj[c] = j + o[1]; ck[c] = k + o[2]; if (fD[q] >= iso) hi++; else lo++; }
      if (!lo || !hi) continue;
      for (const tt of TETS) {
        const ins = [], outs = [];
        for (const c of tt) (cv[c] >= iso ? ins : outs).push(c);
        if (ins.length === 0 || ins.length === 4) continue;
        if (ins.length === 1) { const a = ins[0]; emit(a, outs[0], 0); emit(a, outs[1], 1); emit(a, outs[2], 2); tri(0, 1, 2); }
        else if (ins.length === 3) { const d = outs[0]; emit(d, ins[0], 0); emit(d, ins[1], 1); emit(d, ins[2], 2); tri(0, 1, 2); }
        else { const [a, b] = ins, [c, d] = outs; emit(a, c, 0); emit(a, d, 1); emit(b, d, 2); emit(b, c, 3); tri(0, 1, 2); tri(0, 2, 3); }
      }
    }
    const geo = this.mesh.geometry; geo.setDrawRange(0, nv);
    for (const n of ["position", "normal", "color", "aGlow"]) geo.attributes[n].needsUpdate = true;
    // nuclei: the cells you see through the skin; muscle cells brighten as they fire
    const nm = this.tmpM, tc = this.tmpC;
    for (let p = 0; p < np; p++) {
      const ty = mt.ty[p], r = ty === 2 ? .026 : ty === 3 ? .022 : .017;
      nm.makeScale(r, r, r); nm.setPosition(pos[p * 3], pos[p * 3 + 1] + oy, pos[p * 3 + 2]); this.nuc.setMatrixAt(p, nm);
      if (ty === 3) tc.copy(this.deep).lerp(bn, this.gp[p] * .9 + .05).multiplyScalar(.9 + this.gp[p] * 1.4);
      else if (ty === 2) tc.copy(bn).multiplyScalar(.9); else tc.copy(this.deep).multiplyScalar(.7);
      this.nuc.setColorAt(p, tc);
    }
    this.nuc.instanceMatrix.needsUpdate = true; this.nuc.instanceColor.needsUpdate = true;
  }
}
function actAt(mt, sp, hz, tstep, out) {                              // muscle clock at a (fractional) step, same table the simulator reads
  const q = tstep * DT * hz * PN, k = Math.floor(q), fr = q - k;
  for (let p = 0; p < mt.np; p++) out[p] = mt.ty[p] === 3 ? lerp(TABLE[(mt.ph[p] + k) % PN], TABLE[(mt.ph[p] + k + 1) % PN], fr) : 0;
}

// ------------------------------------------------------------------ the race
const racers = [], trailsGroup = new THREE.Group(); W.add(trailsGroup);
const marks = new THREE.Group(); W.add(marks);
let gen = 0, T = 0, playing = true, fast = store.get("ev_fast") !== "0", dur = 1, view = "follow", pendingGen = -1, buildT = 0;
const confetti = { pts: null, vel: null, life: 0 };
const tmpPos = new Float32Array(130 * 3), tmpAct = new Float32Array(130);
function disposeRacers() { for (const r of racers) { W.remove(r.body.group); r.body.dispose(); trailsGroup.remove(r.trail); r.trail.geometry.dispose(); } racers.length = 0; while (marks.children.length) marks.remove(marks.children[0]); }
async function startGen(g, front = true) {
  g = clamp(g, 0, NG - 1); pendingGen = g; document.body.classList.add("wait");
  await ensure(g, front);
  if (pendingGen !== g) return;
  document.body.classList.remove("wait");
  disposeRacers(); gen = g; T = 0; dur = 1;
  gids(g).forEach((id, k) => {
    const r = R[id], body = new Body(id), lane = LANES[k % LANES.length];
    body.update(r.frames.subarray(0, r.np * 3), tmpAct, 0, lane); W.add(body.group);
    const n = r.nf, tp = new Float32Array(n * 3), tcl = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) { let cx = 0; for (let p = 0; p < r.np; p++) cx += r.frames[i * r.np * 3 + p * 3]; cx /= r.np; tp[i * 3] = cx; tp[i * 3 + 1] = lane; tp[i * 3 + 2] = hAt(cx) + .012; tcl[i * 3] = body.base.r; tcl[i * 3 + 1] = body.base.g; tcl[i * 3 + 2] = body.base.b; }
    const tg = new THREE.BufferGeometry(); tg.setAttribute("position", new THREE.BufferAttribute(tp, 3)); tg.setAttribute("color", new THREE.BufferAttribute(tcl, 3)); tg.setDrawRange(0, 1);
    const trail = new THREE.Line(tg, new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, opacity: .9 })); trail.frustumCulled = false; trailsGroup.add(trail);
    racers.push({ id, r, body, lane, trail, tp, done: false, doneT: 0, x: .6, z: .2, hz: C[id].hz, k, vig: 1 }); dur = Math.max(dur, r.nf / FPS);
  });
  flags.forEach(f => { f.obj.visible = f.gen <= g; });
  updateHud(); drawStrip();
  for (const a of [1, 2]) if (g + a < NG) ensure(g + a, false);
}

// ------------------------------------------------------------------ camera
const cam = { yaw: -.22, pitch: .36, dist: 3.8, tx: 1, ty: .3, zoom: 1, auto: 3.8 };
let drag = null;
canvas.addEventListener("pointerdown", e => { canvas.setPointerCapture(e.pointerId); drag = { x: e.clientX, y: e.clientY }; canvas.classList.add("drag"); });
canvas.addEventListener("pointermove", e => { if (!drag) return; cam.yaw -= (e.clientX - drag.x) * .006; cam.pitch = clamp(cam.pitch + (e.clientY - drag.y) * .004, .04, 1.4); drag.x = e.clientX; drag.y = e.clientY; });
const endDrag = () => { drag = null; canvas.classList.remove("drag"); };
canvas.addEventListener("pointerup", endDrag); canvas.addEventListener("pointercancel", endDrag);
canvas.addEventListener("wheel", e => { e.preventDefault(); if (view === "overview") cam.dist = clamp(cam.dist * Math.exp(e.deltaY * .001), 6, 60); else cam.zoom = clamp(cam.zoom * Math.exp(e.deltaY * .001), .4, 2.5); }, { passive: false });
function updateCamera(dt) {
  let tx, ty, dist = cam.dist, ly = 0;
  if (view === "overview") { tx = CL * .5; ty = .6; if (cam.dist < 20) cam.dist = lerp(cam.dist, 30, dt * 1.2); dist = cam.dist; }
  else if (racers.length) {
    // follow the leader closely; the others stay in frame while they are near, the minimap tracks the rest
    let lead = racers[0]; for (const r of racers) if (r.x > lead.x) lead = r;
    let sx = 0, n = 0; for (const r of racers) if (r.x > lead.x - 1.6) { sx += r.x; n++; }
    tx = lerp(sx / n, lead.x, .5) + .2; ty = lead.z;
    cam.auto = lerp(cam.auto || 3.8, 3.8, 1 - Math.exp(-dt * 1.5)); dist = cam.auto * cam.zoom; ly = -.3;
  } else { tx = 1; ty = .3; }
  const k = 1 - Math.exp(-dt * 3.0); cam.tx = lerp(cam.tx, tx, k); cam.ty = lerp(cam.ty, ty, k);
  const d = dist, cx = cam.tx, cz = cam.ty, yaw = cam.yaw, pitch = view === "overview" ? Math.max(cam.pitch, .45) : cam.pitch;
  camera.position.set(cx + Math.sin(yaw) * d * Math.cos(pitch), cz + Math.sin(pitch) * d + .1, ly + Math.cos(yaw) * d * Math.cos(pitch));
  camera.position.y = Math.max(camera.position.y, sideH(camera.position.x, -camera.position.z) + .45);
  camera.lookAt(cx, cz + .1, ly);
  camera.aspect = canvas.clientWidth / canvas.clientHeight; camera.updateProjectionMatrix();
  sun.position.set(cx + 5, cz + 7, 4); sun.target.position.set(cx, cz, 0); sun.target.updateMatrixWorld(); sky.position.copy(camera.position);
}

// ------------------------------------------------------------------ HUD
const legend = $("#legend");
SPN.forEach((n, i) => { const d = document.createElement("div"); d.className = "sp"; d.innerHTML = `<div class="dot" style="background:${SPC[i]};width:14px;height:14px"></div>`; d.title = n; legend.appendChild(d); });
const mapBar = $("#mapBar");
zones.forEach(z => { const i = document.createElement("i"); i.style.width = ((z.b - z.a) / CL * 100) + "%"; i.style.background = "#" + z.c.getHexString(); mapBar.appendChild(i); });
const dotsEl = document.createElement("div"); dotsEl.className = "dots"; mapBar.appendChild(dotsEl);
const recEl = document.createElement("div"); recEl.className = "rec"; dotsEl.appendChild(recEl);
const dotEls = []; for (let i = 0; i < NR; i++) { const b = document.createElement("b"); dotsEl.appendChild(b); dotEls.push(b); }
$("#genT").textContent = "/ " + (NG - 1);
function updateHud() {
  $("#genN").textContent = gen;
  const sp = P.gens[gen].species, tot = sp.reduce((a, b) => a + b, 0) || 1;
  [...legend.children].forEach((el, i) => { const sh = sp[i] / tot, s = 8 + Math.sqrt(sh) * 30, d = el.firstChild; d.style.width = d.style.height = s + "px"; el.style.opacity = sp[i] ? 1 : .25; });
  racers.forEach((r, i) => { dotEls[i].style.background = SPC[C[r.id].s]; dotEls[i].style.display = "block"; }); for (let i = racers.length; i < NR; i++) dotEls[i].style.display = "none";
}
// ------------------------------------------------------------------ the generation strip
const strip = $("#strip"), cs = $("#cs"), tip = $("#tip");
const thumbs = {}; let thumbsReady = false;
async function makeThumbs() {
  const tr = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true }); tr.setSize(150, 100); tr.setPixelRatio(2); tr.outputEncoding = THREE.sRGBEncoding; tr.toneMapping = THREE.ACESFilmicToneMapping;
  const ts = new THREE.Scene(), tc = new THREE.PerspectiveCamera(30, 1.5, .05, 20); ts.add(new THREE.HemisphereLight(0xffffff, 0x8a7a60, 1.1)); const dl = new THREE.DirectionalLight(0xffffff, 2.4); dl.position.set(2, 4, 3); ts.add(dl);
  const TW = new THREE.Group(); TW.rotation.x = -Math.PI / 2; ts.add(TW);
  const want = [...new Set(P.gens.map(g => g.ids[0]))], z = new Float32Array(130);
  for (const id of want) {
    const body = new Body(id, { thumb: true }), mt = body.mt, pos = new Float32Array(mt.np * 3);
    mt.rest.forEach((r, i) => { pos[i * 3] = r[0]; pos[i * 3 + 1] = r[1]; pos[i * 3 + 2] = r[2]; });
    for (let p = 0; p < mt.np; p++) z[p] = mt.ty[p] === 3 ? .4 : 0;
    body.update(pos, z, .9, 0); TW.add(body.group); body.group.updateMatrixWorld(true);
    const bb = new THREE.Box3(); mt.rest.forEach(r => bb.expandByPoint(new THREE.Vector3(r[0], r[1], r[2]))); bb.expandByScalar(.06); const c = bb.getCenter(new THREE.Vector3()), s = bb.getSize(new THREE.Vector3()), Rr = Math.max(s.x, s.y, s.z) * 1.0;
    tc.position.set(c.x + Rr * 1.1, c.y + Rr * .45, c.z + Rr * 2.1); tc.lookAt(c.x, c.y, c.z); tr.render(ts, tc);
    const img = new Image(); img.src = tr.domElement.toDataURL("image/png"); thumbs[id] = img; TW.remove(body.group); body.dispose();
  }
  tr.dispose(); thumbsReady = true; drawStrip();
}
const YMAX = Math.min(CL, Math.max(6, Math.max(...P.gens.map(g => g.record)) * 1.12 + P.start));
const stripLayout = () => { const r = cs.getBoundingClientRect(); return { w: r.width, h: r.height, x0: 22, x1: r.width - 16, ty: 8, th: 52, cy0: 66, cy1: r.height - 20 }; };
const gx = (L, g) => L.x0 + (NG > 1 ? g / (NG - 1) : .5) * (L.x1 - L.x0), gy = (L, d) => L.cy1 - clamp(d / YMAX, 0, 1) * (L.cy1 - L.cy0);
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
function drawStrip() {
  const d = Math.min(window.devicePixelRatio || 1, 2), r = cs.getBoundingClientRect(); if (r.width < 10) return; cs.width = r.width * d; cs.height = r.height * d;
  const g = cs.getContext("2d"); g.setTransform(d, 0, 0, d, 0, 0); const L = stripLayout(); g.clearRect(0, 0, L.w, L.h);
  zones.forEach(z => { g.fillStyle = "#" + z.c.getHexString(); g.globalAlpha = .32; const y0 = gy(L, z.b), y1 = gy(L, z.a); g.fillRect(L.x0 - 6, y0, L.x1 - L.x0 + 12, y1 - y0); });
  g.globalAlpha = 1; const ink = css("--ink"), acc = css("--acc");
  g.strokeStyle = acc; g.globalAlpha = .6; g.setLineDash([3, 4]); g.beginPath(); g.moveTo(L.x0 - 6, gy(L, FIN)); g.lineTo(L.x1 + 6, gy(L, FIN)); g.stroke(); g.setLineDash([]); g.globalAlpha = 1;
  P.gens.forEach((gd, gi) => { gd.progress.slice(0, NR).forEach((p, k) => { const id = gd.ids[k]; g.fillStyle = SPC[C[id].s]; g.globalAlpha = gi === gen ? 1 : .6; g.beginPath(); g.arc(gx(L, gi), gy(L, p + P.start), gi === gen ? 3.4 : 2.1, 0, 7); g.fill(); }); });
  g.globalAlpha = 1; g.strokeStyle = ink; g.lineWidth = 1.6; g.beginPath(); P.gens.forEach((gd, gi) => { const x = gx(L, gi), y = gy(L, gd.record + P.start); gi ? g.lineTo(x, y) : g.moveTo(x, y); }); g.stroke();
  if (thumbsReady) { let lastX = -99; P.gens.forEach((gd, gi) => { const x = gx(L, gi); if (x - lastX >= 78 || gi === NG - 1 || gi === 0) { const im = thumbs[gd.ids[0]]; if (im && im.complete) { g.globalAlpha = gi === gen ? 1 : .92; g.drawImage(im, clamp(x - 33, 2, L.w - 68), L.ty - 2, 66, 44); g.globalAlpha = 1; } lastX = x; } }); }
  const px = gx(L, gen); g.strokeStyle = acc; g.lineWidth = 2; g.beginPath(); g.moveTo(px, L.cy0 - 4); g.lineTo(px, L.cy1 + 6); g.stroke(); g.fillStyle = acc; g.beginPath(); g.arc(px, L.cy1 + 6, 4, 0, 7); g.fill();
}
function stripGen(e) { const r = cs.getBoundingClientRect(), L = stripLayout(); return clamp(Math.round((e.clientX - r.left - L.x0) / (L.x1 - L.x0) * (NG - 1)), 0, NG - 1); }
let scrub = false;
strip.addEventListener("pointerdown", e => { scrub = true; strip.setPointerCapture(e.pointerId); startGen(stripGen(e)); playing = true; });
strip.addEventListener("pointermove", e => { const g = stripGen(e), L = stripLayout(); tip.style.left = gx(L, g) + "px"; tip.style.top = gy(L, P.gens[g].record + P.start) + "px"; tip.textContent = `gen ${g} · ${P.gens[g].record.toFixed(1)} m`; tip.style.opacity = 1; if (scrub && g !== gen && g !== pendingGen) startGen(g); });
strip.addEventListener("pointerup", () => scrub = false); strip.addEventListener("pointerleave", () => tip.style.opacity = 0);

// ------------------------------------------------------------------ controls
const PLAY = '<svg viewBox="0 0 24 24" width="18" height="18"><path d="M7 4.5v15l13-7.5z" fill="currentColor"/></svg>', PAUSE = '<svg viewBox="0 0 24 24" width="18" height="18"><rect x="6" y="4.5" width="4" height="15" rx="1" fill="currentColor"/><rect x="14" y="4.5" width="4" height="15" rx="1" fill="currentColor"/></svg>';
const setPlay = v => { playing = v; $("#bPlay").innerHTML = playing ? PAUSE : PLAY; };
$("#bPlay").onclick = () => setPlay(!playing); setPlay(true);
$("#bPrev").onclick = () => startGen(gen - 1); $("#bNext").onclick = () => startGen(gen + 1);
const spd = $("#bSpeed"), showSpeed = () => { spd.textContent = fast ? "fast" : "1×"; spd.classList.toggle("on", fast); }; spd.onclick = () => { fast = !fast; store.set("ev_fast", fast ? "1" : "0"); showSpeed(); }; showSpeed();
$("#bView").onclick = () => { view = view === "follow" ? "overview" : "follow"; cam.dist = 30; cam.zoom = 1; };
$("#bTheme").onclick = () => { nightTo = nightTo ? 0 : 1; store.set("ev_theme", nightTo ? "night" : "day"); };
addEventListener("keydown", e => { if (e.code === "Space") { e.preventDefault(); setPlay(!playing); } else if (e.key === "ArrowRight") startGen(gen + 1); else if (e.key === "ArrowLeft") startGen(gen - 1); else if (e.key === "o") $("#bView").click(); else if (e.key === "n") $("#bTheme").click(); });
function fit() { renderer.setSize(innerWidth, innerHeight, false); drawStrip(); }
addEventListener("resize", fit);

// ------------------------------------------------------------------ confetti, fireflies
function burst(x, y, z) {
  const n = 220, g = new THREE.BufferGeometry(), p = new Float32Array(n * 3), c = new Float32Array(n * 3), v = new Float32Array(n * 3), pal = ["#f3c76a", "#fff3d1", "#ee8458", "#7fc4b4", "#8fb2e6"].map(col);
  for (let i = 0; i < n; i++) { p[i * 3] = x; p[i * 3 + 1] = y; p[i * 3 + 2] = z + 1.4; const a = Math.random() * 6.283, s = .6 + Math.random() * 2; v[i * 3] = Math.cos(a) * s * .6; v[i * 3 + 1] = Math.sin(a) * s; v[i * 3 + 2] = 1 + Math.random() * 3; const cc = pal[i % pal.length]; c[i * 3] = cc.r; c[i * 3 + 1] = cc.g; c[i * 3 + 2] = cc.b; }
  g.setAttribute("position", new THREE.BufferAttribute(p, 3)); g.setAttribute("color", new THREE.BufferAttribute(c, 3));
  if (confetti.pts) W.remove(confetti.pts);
  confetti.pts = new THREE.Points(g, new THREE.PointsMaterial({ size: .05, vertexColors: true, transparent: true, depthWrite: false })); confetti.pts.frustumCulled = false; confetti.vel = v; confetti.life = 3.2; W.add(confetti.pts);
}
const dust = (() => { const n = 300, g = new THREE.BufferGeometry(), p = new Float32Array(n * 3); for (let i = 0; i < n; i++) { p[i * 3] = (Math.random() - .5) * 14; p[i * 3 + 1] = Math.random() * 2.5; p[i * 3 + 2] = (Math.random() - .5) * 8; }
  g.setAttribute("position", new THREE.BufferAttribute(p, 3)); const m = new THREE.Points(g, new THREE.PointsMaterial({ size: .03, color: 0xfff1cf, transparent: true, opacity: .55, depthWrite: false })); m.frustumCulled = false; scene.add(m); return m; })();

// ------------------------------------------------------------------ main loop
const loadingEl = $("#loading");
function frame(dt) {
  if (Math.abs(night - nightTo) > .002) { night += Math.sign(nightTo - night) * Math.min(Math.abs(nightTo - night), dt / .9); applyTheme(night); drawStrip(); }
  const sp = fast ? Math.max(1, dur / 9) : 1;
  if (playing && racers.length) T += dt * sp;
  let done = 0;
  racers.forEach((rc, k) => {
    const r = rc.r, f = Math.min(T * FPS, r.nf - 1), i0 = Math.floor(f), i1 = Math.min(i0 + 1, r.nf - 1), a = f - i0, n = r.np * 3, A = r.frames;
    for (let q = 0; q < n; q++) tmpPos[q] = A[i0 * n + q] + (A[i1 * n + q] - A[i0 * n + q]) * a;
    const stopped = T * FPS >= r.nf - 1;
    if (stopped && !rc.done) { rc.done = true; rc.doneT = T; endMark(rc); if (r.finished) burst(rc.x, rc.lane, hAt(rc.x)); }
    rc.vig = rc.done ? 1 - sstep(0, 1.6, T - rc.doneT) * .9 : 1;
    actAt(rc.body.mt, 0, rc.hz, f * REC, tmpAct);
    rc.body.update(tmpPos, tmpAct, rc.vig, rc.lane);
    let cx = 0, cz = 0; for (let p = 0; p < r.np; p++) { cx += tmpPos[p * 3]; cz += tmpPos[p * 3 + 2]; } rc.x = cx / r.np; rc.z = cz / r.np;
    rc.trail.geometry.setDrawRange(0, Math.max(2, i0 + 1));
    if (rc.done) done++;
    const de = dotEls[k]; if (de) { de.style.left = clamp(rc.x / CL, 0, 1) * 100 + "%"; de.style.opacity = rc.done ? .45 : 1; }
  });
  const lead = racers.reduce((a, r) => Math.max(a, r.x), 0); $("#dist").textContent = Math.max(0, lead - P.start).toFixed(1);
  recEl.style.left = clamp((P.gens[gen].record + P.start) / CL, 0, 1) * 100 + "%";
  finish.userData.glow.material.opacity = .32 + .12 * Math.sin(performance.now() / 500) + glowK * .15;
  flags.forEach(f => { f.obj.userData.cloth.rotation.z = Math.sin(performance.now() / 380 + f.x) * .12; });
  if (confetti.pts && confetti.life > 0) { confetti.life -= dt; const p = confetti.pts.geometry.attributes.position.array, v = confetti.vel; for (let i = 0; i < p.length / 3; i++) { v[i * 3 + 2] -= 5 * dt; p[i * 3] += v[i * 3] * dt; p[i * 3 + 1] += v[i * 3 + 1] * dt; p[i * 3 + 2] += v[i * 3 + 2] * dt; if (p[i * 3 + 2] < .02) { p[i * 3 + 2] = .02; v[i * 3 + 2] *= -.2; v[i * 3] *= .6; v[i * 3 + 1] *= .6; } } confetti.pts.geometry.attributes.position.needsUpdate = true; confetti.pts.material.opacity = clamp(confetti.life, 0, 1); }
  if (playing && racers.length && done === racers.length && T - Math.max(...racers.map(r => r.doneT)) > (fast ? 1.0 : 1.8)) { if (gen < NG - 1) startGen(gen + 1); else setPlay(false); }
  updateCamera(dt);
  dust.position.set(cam.tx, 0, 0); dust.rotation.x = -Math.PI / 2; const dp = dust.geometry.attributes.position.array; for (let i = 0; i < dp.length; i += 3) { dp[i] += dt * .08; dp[i + 1] += Math.sin(performance.now() / 1500 + i) * dt * .03; if (dp[i] > 7) dp[i] = -7; } dust.geometry.attributes.position.needsUpdate = true;
  dust.material.opacity = .25 + glowK * .5;
  renderer.render(scene, camera);
}
function endMark(rc) { const x = rc.x, s = new THREE.Mesh(new THREE.CylinderGeometry(.05, .06, .02, 16).rotateX(Math.PI / 2), new THREE.MeshStandardMaterial({ color: rc.body.base, roughness: .5, emissive: rc.body.base, emissiveIntensity: .35 })); s.position.set(x, rc.lane, hAt(x) + .012); marks.add(s); }
let last = performance.now();
const st = { manual: false };
function loop(now) { const dt = Math.min((now - last) / 1000, .1); last = now; if (!st.manual) frame(dt); requestAnimationFrame(loop); }
fit(); applyTheme(night); cam.tx = 1;
await startGen(0);
loadingEl.classList.add("done"); setTimeout(() => loadingEl.remove(), 900);
makeThumbs();
window.__ev = { st, startGen, frame, ensure, get T() { return T; }, set T(v) { T = v; }, setView(v) { view = v; }, cam, setNight(v) { night = nightTo = v ? 1 : 0; applyTheme(night); }, setPlaying: setPlay, get gen() { return gen; }, P, renderer, scene, camera, racers, setFast(v) { fast = v; showSpeed(); }, get dur() { return dur; } };
requestAnimationFrame(loop);
})().catch(e => { console.error(e); const l = document.getElementById("loading"); if (l) l.innerHTML = "<div><b>Could not start</b>" + String(e && e.message || e) + "</div>"; });
