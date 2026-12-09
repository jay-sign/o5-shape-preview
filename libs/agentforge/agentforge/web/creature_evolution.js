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
const SPC = ["#4fb5a5", "#6f9bd8", "#e0a43a", "#d9724a", "#c2587a"];
const SPN = P.species, FPS = P.fps, NG = P.gens.length;

async function gunzip(b64) {
  const bin = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
  const ds = new DecompressionStream("gzip");
  return await new Response(new Blob([bin]).stream().pipeThrough(ds)).arrayBuffer();
}
const hb = await gunzip(P.course.h); const H = new Int16Array(hb).map ? Array.from(new Int16Array(hb), v => v / 1000) : [];
const pk = await gunzip(P.pack.data);
const POS = new Uint16Array(pk, 0, P.pack.npos), QUAT = new Int16Array(pk, P.pack.npos * 2);
const CL = P.course.length, DX = P.course.dx, FIN = P.course.finish;
const hAt = x => { const f = clamp(x / DX, 0, H.length - 1.001), i = Math.floor(f); return lerp(H[i], H[i + 1], f - i); };
const C = P.creatures;

// ------------------------------------------------------------------ renderer
if (THREE.ColorManagement) THREE.ColorManagement.legacyMode = false;
const canvas = $("#gl");
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
renderer.outputEncoding = THREE.sRGBEncoding; renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.05;
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(36, 1, 0.1, 400);
const W = new THREE.Group(); W.rotation.x = -Math.PI / 2; scene.add(W);          // everything inside W uses physics coordinates (x forward, y left, z up)

// ------------------------------------------------------------------ theme
const TH = {
  day: { skyTop: "#6fa6c9", skyMid: "#f3dcb4", skyLow: "#f8c995", fog: "#efd2a8", sun: "#ffd9a3", sunI: 2.6, hemiSky: "#cfe3f2", hemiGround: "#b59a73", hemiI: .9, exp: 1.0, star: 0, glow: 0 },
  night: { skyTop: "#070b1c", skyMid: "#1a2447", skyLow: "#3a3f66", fog: "#1b2240", sun: "#8ea8ff", sunI: 0.95, hemiSky: "#41507f", hemiGround: "#1e2133", hemiI: .75, exp: 1.0, star: 1, glow: 1 }
};
const col = h => new THREE.Color(h);
const skyMat = new THREE.ShaderMaterial({ side: THREE.BackSide, depthWrite: false, fog: false, uniforms: { t: { value: col("#000") }, m: { value: col("#000") }, l: { value: col("#000") } },
  vertexShader: "varying vec3 p;void main(){p=normalize(position);gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0);}",
  fragmentShader: "uniform vec3 t,m,l;varying vec3 p;void main(){float h=clamp(p.y,-0.1,1.0);vec3 c=mix(l,m,smoothstep(-0.05,0.25,h));c=mix(c,t,smoothstep(0.2,0.85,h));gl_FragColor=vec4(c,1.0);}" });
const sky = new THREE.Mesh(new THREE.SphereGeometry(300, 24, 16), skyMat); sky.renderOrder = -10; scene.add(sky);
const hemi = new THREE.HemisphereLight(0xffffff, 0x887755, .8); scene.add(hemi);
const sun = new THREE.DirectionalLight(0xffffff, 2.5); sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048);
const sc = sun.shadow.camera; sc.left = -16; sc.right = 16; sc.top = 12; sc.bottom = -12; sc.near = 1; sc.far = 80; sun.shadow.bias = -0.0004; sun.shadow.normalBias = 0.03;
scene.add(sun); scene.add(sun.target);
scene.fog = new THREE.FogExp2(0xefd2a8, 0.012);
const stars = (() => { const g = new THREE.BufferGeometry(), n = 700, p = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) { const a = Math.random() * 6.283, e = Math.random() * 1.2 + .08, r = 280; p[i * 3] = Math.cos(a) * Math.cos(e) * r; p[i * 3 + 1] = Math.sin(e) * r; p[i * 3 + 2] = Math.sin(a) * Math.cos(e) * r; }
  g.setAttribute("position", new THREE.BufferAttribute(p, 3)); const m = new THREE.Points(g, new THREE.PointsMaterial({ color: 0xffffff, size: 1.6, sizeAttenuation: false, transparent: true, opacity: 0, fog: false, depthWrite: false })); scene.add(m); return m; })();
let night = store.get("ev_theme") === "night" ? 1 : 0, nightTo = night;
function applyTheme(t) {
  const D = TH.day, N = TH.night, L = k => col(D[k]).lerp(col(N[k]), t);
  skyMat.uniforms.t.value.copy(L("skyTop")); skyMat.uniforms.m.value.copy(L("skyMid")); skyMat.uniforms.l.value.copy(L("skyLow"));
  scene.fog.color.copy(L("fog")); scene.fog.density = lerp(.011, .016, t);
  sun.color.copy(L("sun")); sun.intensity = lerp(D.sunI, N.sunI, t); hemi.color.copy(L("hemiSky")); hemi.groundColor.copy(L("hemiGround")); hemi.intensity = lerp(D.hemiI, N.hemiI, t);
  renderer.toneMappingExposure = lerp(D.exp, N.exp, t); stars.material.opacity = t; glowK = t; baseMat.color.copy(col('#8aa467').lerp(col('#1d2c3c'), t));
  const dn = t > .5 ? "night" : "day"; if (document.documentElement.dataset.theme !== dn) document.documentElement.dataset.theme = dn;
  document.body.style.background = "#" + L("fog").getHexString();
}
let glowK = 0;
const baseMat = new THREE.MeshStandardMaterial({ color: '#7d9a5c', roughness: 1 });

// ------------------------------------------------------------------ terrain
const ZC = { Meadow: "#86b062", Dunes: "#dfc48c", Steps: "#c6bba8", Pit: "#a89887", Rubble: "#8e8780", Ridge: "#789563", Descent: "#b6ac8c", Boulders: "#bb7c5c", Finish: "#dccb9b" };
const zones = P.course.zones.map(z => ({ n: z[0], a: z[1], b: z[2], c: col(ZC[z[0]] || "#b0a090") }));
function zoneColor(x, out) {
  out.setRGB(0, 0, 0); let wsum = 0;
  for (const z of zones) { const w = sstep(z.a - 1.4, z.a + .8, x) * (1 - sstep(z.b - .8, z.b + 1.4, x)); out.r += z.c.r * w; out.g += z.c.g * w; out.b += z.c.b * w; wsum += w; }
  if (wsum < 1e-4) out.copy(zones[0].c); else out.multiplyScalar(1 / wsum);
}
const LANE = 4.6;
function sideH(x, y) {                                                       // the land beside the course: hills that rise into canyon walls
  const a = Math.abs(y), s = sstep(LANE, LANE + 2.6, a), wall = Math.pow(Math.max(0, a - LANE - 9) / 12, 1.8) * 9;
  return hAt(x) * (1 - s) + s * (-0.1 + fbm(x * .22 + 3, y * .22) * .7 + wall);
}
const terrain = (() => {
  const xs = []; for (let x = 0; x <= CL + 0.001; x += 0.1) xs.push(x);
  const ys = []; for (let y = -34; y < -LANE; y += 1.6) ys.push(y); for (let y = -LANE; y <= LANE + 1e-6; y += 0.4) ys.push(Math.round(y * 100) / 100); for (let y = LANE + 1.6; y <= 34; y += 1.6) ys.push(y);
  const nx = xs.length, ny = ys.length, pos = new Float32Array(nx * ny * 3), colr = new Float32Array(nx * ny * 3), idx = [];
  const c = new THREE.Color(), tmp = new THREE.Color();
  const ext = 18;                                                              // run the land past both ends so the course sits in a landscape
  for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
    const x = xs[i], y = ys[j], k = (j * nx + i) * 3, z = sideH(x, y);
    pos[k] = x; pos[k + 1] = y; pos[k + 2] = z;
    zoneColor(x, c);
    const slope = Math.abs(sideH(x + .15, y) - sideH(x - .15, y)) / .3, a = Math.abs(y);
    const rock = sstep(.5, 1.4, slope) * .8 + sstep(LANE + 1, LANE + 6, a) * .55;
    tmp.setRGB(.5, .47, .44); c.lerp(tmp, clamp(rock, 0, .85));
    const grass = sstep(LANE, LANE + 1.5, a) * (1 - rock) * .6; tmp.set("#6f8f58"); c.lerp(tmp, grass);
    const n = fbm(x * 1.7, y * 1.7) - .5, n2 = fbm(x * 7.1 + 9, y * 7.1) - .5;
    const shade = 1 + n * .22 + n2 * .12 - (z < -0.05 ? .25 : 0) + (a < LANE ? (a < 2.9 ? .05 : 0) : 0);
    colr[k] = c.r * shade; colr[k + 1] = c.g * shade; colr[k + 2] = c.b * shade;
  }
  for (let j = 0; j < ny - 1; j++) for (let i = 0; i < nx - 1; i++) { const a = j * nx + i; idx.push(a, a + 1, a + nx, a + 1, a + nx + 1, a + nx); }
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.BufferAttribute(pos, 3)); g.setAttribute("color", new THREE.BufferAttribute(colr, 3)); g.setIndex(idx); g.computeVertexNormals();
  const m = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: .96, metalness: 0 })); m.receiveShadow = true; W.add(m); return m;
})();
// ground beyond the two ends
for (const [x0, x1] of [[-30, 0.05], [CL - 0.05, CL + 30]]) {
  const g = new THREE.PlaneGeometry(x1 - x0, 70, 1, 1); const m = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ color: x0 < 0 ? "#86b062" : "#dccb9b", roughness: 1 }));
  m.position.set((x0 + x1) / 2, 0, (x0 < 0 ? hAt(0) : hAt(CL)) - 0.02); m.receiveShadow = true; W.add(m);
}
{ const m = new THREE.Mesh(new THREE.PlaneGeometry(900, 900), baseMat); m.position.set(CL / 2, 0, -0.6); m.receiveShadow = true; W.add(m); }
// rocks and trees
const rng = (() => { let s = 12345; return () => (s = (s * 16807) % 2147483647) / 2147483647; })();
(() => {
  const n = 260, g = new THREE.IcosahedronGeometry(1, 1), m = new THREE.MeshStandardMaterial({ roughness: .95, flatShading: true }), im = new THREE.InstancedMesh(g, m, n), d = new THREE.Object3D();
  for (let i = 0; i < n; i++) {
    const x = rng() * CL, side = rng() < .5 ? -1 : 1, y = side * (LANE + (side < 0 ? 9 : 4) + Math.pow(rng(), 1.5) * 16), s = .2 + Math.pow(rng(), 3) * 1.5;
    d.position.set(x, y, sideH(x, y) + s * .25); d.scale.set(s * (.8 + rng() * .6), s * (.8 + rng() * .6), s * (.55 + rng() * .5)); d.rotation.set(rng() * 3, rng() * 3, rng() * 3); d.updateMatrix(); im.setMatrixAt(i, d.matrix);
    const t = .42 + rng() * .22; im.setColorAt(i, new THREE.Color(t, t * .97, t * .92));
  }
  im.castShadow = true; im.receiveShadow = true; W.add(im);
  const nt = 130, trunk = new THREE.CylinderGeometry(.08, .12, 1, 6).rotateX(Math.PI / 2).translate(0, 0, .5), cone = new THREE.ConeGeometry(.7, 1.7, 7).rotateX(Math.PI / 2);
  const tm = new THREE.InstancedMesh(trunk, new THREE.MeshStandardMaterial({ color: "#5a4632", roughness: 1 }), nt), cm = new THREE.InstancedMesh(cone, new THREE.MeshStandardMaterial({ roughness: .9, flatShading: true }), nt * 2);
  for (let i = 0; i < nt; i++) {
    let x = rng() * CL; const side = rng() < .5 ? -1 : 1, y = side * (LANE + (side < 0 ? 9 : 3) + rng() * 14);
    const z = sideH(x, y), s = .8 + rng() * 1.6, ok = (x < 12 || (x > 26 && x < 36)) || rng() < .25;
    const sc2 = ok ? s : 0.001;
    d.position.set(x, y, z); d.scale.set(sc2, sc2, sc2 * 1.4); d.rotation.set(0, 0, rng() * 6); d.updateMatrix(); tm.setMatrixAt(i, d.matrix);
    for (let k = 0; k < 2; k++) { d.position.set(x, y, z + sc2 * (1.1 + k * .8)); d.scale.set(sc2 * (1.2 - k * .4), sc2 * (1.2 - k * .4), sc2 * (1.0 - k * .15)); d.updateMatrix(); cm.setMatrixAt(i * 2 + k, d.matrix); const gcol = new THREE.Color().setHSL(.27 + rng() * .06, .35, .26 + rng() * .1 + k * .04); cm.setColorAt(i * 2 + k, gcol); }
  }
  tm.castShadow = cm.castShadow = true; W.add(tm); W.add(cm);
})();
// distance posts and the start line
function textSprite(txt, size = 128) {
  const cv = document.createElement("canvas"); cv.width = cv.height = size; const g = cv.getContext("2d");
  g.fillStyle = "rgba(255,248,232,.92)"; g.beginPath(); g.arc(size / 2, size / 2, size / 2 - 3, 0, 7); g.fill();
  g.fillStyle = "#3a2d1c"; g.font = `600 ${size * .46}px "IBM Plex Mono",monospace`; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText(txt, size / 2, size / 2 + 3);
  const t = new THREE.CanvasTexture(cv); t.encoding = THREE.sRGBEncoding; const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: t, depthWrite: false, transparent: true, fog: true })); return s;
}
for (let x = 5; x < CL - 1; x += 5) {
  const y = LANE + .3, z = sideH(x, y), post = new THREE.Mesh(new THREE.CylinderGeometry(.05, .06, 1.2, 8).rotateX(Math.PI / 2), new THREE.MeshStandardMaterial({ color: "#efe5d0", roughness: .7 }));
  post.position.set(x, y, z + .6); post.castShadow = true; W.add(post);
  const sp = textSprite(String(x)); sp.scale.set(.62, .62, 1); sp.position.set(x, y, z + 1.45); W.add(sp);
}
(() => { const m = new THREE.Mesh(new THREE.PlaneGeometry(.18, LANE * 1.7), new THREE.MeshBasicMaterial({ color: "#fff7e6", transparent: true, opacity: .75 })); m.position.set(1.0, 0, hAt(1.0) + .02); W.add(m); })();
// the finish
const finish = new THREE.Group(); W.add(finish);
(() => {
  const gold = new THREE.MeshStandardMaterial({ color: "#f3c76a", emissive: "#f3a93a", emissiveIntensity: .5, roughness: .35, metalness: .4 });
  const z0 = hAt(FIN);
  for (const s of [-1, 1]) { const p = new THREE.Mesh(new THREE.CylinderGeometry(.12, .16, 3.4, 12).rotateX(Math.PI / 2), gold); p.position.set(FIN, s * LANE * .9, z0 + 1.7); p.castShadow = true; finish.add(p); }
  const arch = new THREE.Mesh(new THREE.TorusGeometry(LANE * .9, .1, 10, 48, Math.PI), gold); arch.rotation.set(0, Math.PI / 2, 0); arch.rotation.order = "ZXY"; arch.rotation.set(Math.PI / 2, 0, Math.PI / 2); arch.position.set(FIN, 0, z0 + 3.4); arch.castShadow = true; finish.add(arch);
  const tape = new THREE.Mesh(new THREE.PlaneGeometry(.04, LANE * 1.8), new THREE.MeshBasicMaterial({ color: "#ffe9b0", transparent: true, opacity: .0, side: THREE.DoubleSide })); finish.userData.tape = tape; tape.position.set(FIN, 0, z0 + .9); finish.add(tape);
  const ringTex = (() => { const c = document.createElement("canvas"); c.width = c.height = 256; const g = c.getContext("2d"), gr = g.createRadialGradient(128, 128, 20, 128, 128, 128); gr.addColorStop(0, "rgba(255,225,150,.9)"); gr.addColorStop(.5, "rgba(255,200,110,.25)"); gr.addColorStop(1, "rgba(255,190,100,0)"); g.fillStyle = gr; g.fillRect(0, 0, 256, 256); return new THREE.CanvasTexture(c); })();
  const glow = new THREE.Mesh(new THREE.PlaneGeometry(10, 10), new THREE.MeshBasicMaterial({ map: ringTex, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, opacity: .0 })); glow.position.set(FIN, 0, z0 + .06); finish.add(glow); finish.userData.glow = glow;
})();
// record flags: one for every distance the population has ever reached
const flagMat = new THREE.MeshStandardMaterial({ color: "#c4552f", roughness: .6, side: THREE.DoubleSide });
const flags = [];
(() => {
  let best = 0;
  P.gens.forEach((g, gi) => { if (g.record > best + 0.35) { best = g.record; flags.push({ gen: gi, x: g.record }); } });
  flags.forEach((f, i) => {
    const grp = new THREE.Group(), x = f.x + 1.0, z = hAt(x);
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(.025, .03, 1.5, 6).rotateX(Math.PI / 2), new THREE.MeshStandardMaterial({ color: "#fff2dc", roughness: .6 })); pole.position.set(x, LANE * 1.05, z + .75); grp.add(pole);
    const cloth = new THREE.Mesh(new THREE.PlaneGeometry(.55, .32).rotateX(Math.PI / 2), flagMat); cloth.position.set(x + .28, LANE * 1.05, z + 1.3); grp.add(cloth);
    grp.userData = { gen: f.gen, cloth }; W.add(grp); f.obj = grp;
  });
})();

// ------------------------------------------------------------------ creatures
const GEOM_Y = new THREE.Vector3(0, 1, 0);
function bodyMats(si, id, night0) {
  const base = col(SPC[si]); const h = {}; base.getHSL(h); const j = (hash(id, 3) - .5);
  const main = new THREE.Color().setHSL((h.h + j * .035 + 1) % 1, clamp(h.s * (.9 + j * .3), 0, 1), clamp(h.l * (.96 + j * .12), .2, .8));
  const limb = main.clone().offsetHSL(0, -.05, -.07);
  return [new THREE.MeshStandardMaterial({ color: main, roughness: .42, metalness: .05, emissive: main, emissiveIntensity: 0 }), new THREE.MeshStandardMaterial({ color: limb, roughness: .5, metalness: .05, emissive: limb, emissiveIntensity: 0 })];
}
const EYE_W = new THREE.MeshStandardMaterial({ color: "#fffdf6", roughness: .25 }), EYE_B = new THREE.MeshStandardMaterial({ color: "#1d1812", roughness: .2 });
function buildCreature(cid, opts = {}) {
  const m = C[cid], root = new THREE.Group(), bodies = [], mats = bodyMats(m.s, cid);
  for (let b = 0; b < m.nb; b++) { const g = new THREE.Group(); g.matrixAutoUpdate = true; root.add(g); bodies.push(g); }
  for (const [bi, type, p, q, sz] of m.geoms) {
    if (type !== 3) continue;
    const rad = sz[0] * 1.3, len = sz[1] * 2, geo = new THREE.CapsuleGeometry(rad, len, 5, 14); geo.rotateX(Math.PI / 2);
    const quat = new THREE.Quaternion(q[1], q[2], q[3], q[0]), ax = new THREE.Vector3(0, 0, 1).applyQuaternion(quat), spine = Math.abs(ax.x) > .9 && bi >= 0 && rad > .03;
    const mesh = new THREE.Mesh(geo, spine ? mats[0] : mats[1]); mesh.position.set(p[0], p[1], p[2]); mesh.quaternion.copy(quat); mesh.castShadow = !opts.thumb; mesh.receiveShadow = false; bodies[bi].add(mesh);
  }
  const [hl, hr] = m.head;
  for (const s of [-1, 1]) {
    const eye = new THREE.Mesh(new THREE.SphereGeometry(hr * .34, 14, 10), EYE_W); eye.position.set(hl + hr * .38, s * hr * .55, hr * .55); bodies[0].add(eye);
    const pup = new THREE.Mesh(new THREE.SphereGeometry(hr * .17, 10, 8), EYE_B); pup.position.set(hl + hr * .38 + hr * .22, s * hr * .55, hr * .58); bodies[0].add(pup);
  }
  return { root, bodies, mats, meta: m, id: cid };
}
function setPose(cr, f, offY = 0) {
  const m = cr.meta, nb = m.nb, i0 = Math.min(Math.floor(f), m.nf - 1), i1 = Math.min(i0 + 1, m.nf - 1), a = clamp(f - i0, 0, 1);
  for (let b = 0; b < nb; b++) {
    const k0 = m.po + (i0 * nb + b) * 3, k1 = m.po + (i1 * nb + b) * 3, q0 = m.qo + (i0 * nb + b) * 4, q1 = m.qo + (i1 * nb + b) * 4, g = cr.bodies[b];
    g.position.set(lerp(POS[k0], POS[k1], a) / 1000 - 4, lerp(POS[k0 + 1], POS[k1 + 1], a) / 1000 - 4 + offY, lerp(POS[k0 + 2], POS[k1 + 2], a) / 1000 - 4);
    let w = QUAT[q0] / 32767, x = QUAT[q0 + 1] / 32767, y = QUAT[q0 + 2] / 32767, z = QUAT[q0 + 3] / 32767;
    let w1 = QUAT[q1] / 32767, x1 = QUAT[q1 + 1] / 32767, y1 = QUAT[q1 + 2] / 32767, z1 = QUAT[q1 + 3] / 32767;
    if (w * w1 + x * x1 + y * y1 + z * z1 < 0) { w1 = -w1; x1 = -x1; y1 = -y1; z1 = -z1; }
    g.quaternion.set(lerp(x, x1, a), lerp(y, y1, a), lerp(z, z1, a), lerp(w, w1, a)).normalize();
  }
}
const rootX = (cr, f) => { const m = cr.meta, i0 = Math.min(Math.floor(f), m.nf - 1), i1 = Math.min(i0 + 1, m.nf - 1), a = clamp(f - i0, 0, 1); return lerp(POS[m.po + i0 * m.nb * 3], POS[m.po + i1 * m.nb * 3], a) / 1000 - 4; };

// ------------------------------------------------------------------ the race: one generation at a time
const LANES = [0, 1.0, -1.0, 2.0, -2.0, 3.0, -3.0, 4.0];
const racers = [];
const trailsGroup = new THREE.Group(); W.add(trailsGroup);
const marks = new THREE.Group(); W.add(marks);
let gen = 0, T = 0, playing = true, fast = store.get("ev_fast") !== "0", dur = 1, view = "follow";
const confetti = { pts: null, vel: null, life: 0 };
const cache = {};
function disposeRacers() { for (const r of racers) { W.remove(r.cr.root); trailsGroup.remove(r.trail); r.trail.geometry.dispose(); r.cr.mats.forEach(m => m.dispose()); } racers.length = 0; while (marks.children.length) marks.remove(marks.children[0]); }
function startGen(g) {
  disposeRacers(); gen = clamp(g, 0, NG - 1); T = 0;
  const ids = P.gens[gen].ids; dur = 1;
  ids.forEach((id, k) => {
    const cr = buildCreature(id), m = C[id], lane = LANES[k % LANES.length];
    W.add(cr.root); cr.root.traverse(o => { o.frustumCulled = false; });
    const n = m.nf, tp = new Float32Array(n * 3), tc = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) { const k0 = m.po + i * m.nb * 3; tp[i * 3] = POS[k0] / 1000 - 4; tp[i * 3 + 1] = lane; tp[i * 3 + 2] = hAt(tp[i * 3]) + .05; const c = cr.mats[0].color; tc[i * 3] = c.r; tc[i * 3 + 1] = c.g; tc[i * 3 + 2] = c.b; }
    const tg = new THREE.BufferGeometry(); tg.setAttribute("position", new THREE.BufferAttribute(tp, 3)); tg.setAttribute("color", new THREE.BufferAttribute(tc, 3)); tg.setDrawRange(0, 1);
    const trail = new THREE.Line(tg, new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, opacity: .85, fog: true })); trail.frustumCulled = false; trailsGroup.add(trail);
    racers.push({ cr, lane, trail, m, done: false, doneT: 0, fade: 0, finished: false, x: 0 }); dur = Math.max(dur, n / FPS);
  });
  const rec = P.gens[gen].record;
  flags.forEach(f => { f.obj.visible = f.gen <= gen; f.obj.userData.cloth.material = flagMat; });
  updateHud(); drawStrip();
}
function endMarks(r) {                                                         // a small stone where each creature stopped
  const m = r.m, last = m.nf - 1, k0 = m.po + last * m.nb * 3, x = POS[k0] / 1000 - 4, z = hAt(x);
  const s = new THREE.Mesh(new THREE.CylinderGeometry(.14, .17, .06, 16).rotateX(Math.PI / 2), new THREE.MeshStandardMaterial({ color: r.cr.mats[0].color, roughness: .6, emissive: r.cr.mats[0].color, emissiveIntensity: .25 })); s.position.set(x, r.lane, z + .035); s.receiveShadow = true; marks.add(s);
}

// ------------------------------------------------------------------ camera
const cam = { x: 2, y: 0, ox: 0, yaw: -.18, pitch: .34, dist: 13, tx: 2, ty: 0.4, view: 0 };
let drag = null, idle = 0;
canvas.addEventListener("pointerdown", e => { canvas.setPointerCapture(e.pointerId); drag = { x: e.clientX, y: e.clientY }; canvas.classList.add("drag"); idle = 0; });
canvas.addEventListener("pointermove", e => { if (!drag) return; cam.yaw -= (e.clientX - drag.x) * .006; cam.pitch = clamp(cam.pitch + (e.clientY - drag.y) * .004, .04, 1.4); drag.x = e.clientX; drag.y = e.clientY; });
const endDrag = () => { drag = null; canvas.classList.remove("drag"); };
canvas.addEventListener("pointerup", endDrag); canvas.addEventListener("pointercancel", endDrag);
canvas.addEventListener("wheel", e => { e.preventDefault(); cam.dist = clamp(cam.dist * Math.exp(e.deltaY * .001), 3, view === "overview" ? 90 : 40); }, { passive: false });
function updateCamera(dt) {
  let tx, ty = .5, dist = cam.dist, pitch = cam.pitch, yaw = cam.yaw;
  if (view === "overview") { tx = CL * .5; dist = Math.max(dist, 20); pitch = Math.max(pitch, .28); ty = 1.0; if (cam.dist < 40) cam.dist = lerp(cam.dist, 58, dt * 1.2); }
  else { let lead = null; for (const r of racers) if (!lead || r.x > lead.x) lead = r; tx = (lead ? lead.x : 2) + 1.2; ty = (lead ? lead.z : .4) + .1; if (cam.dist > 40) cam.dist = lerp(cam.dist, 13, dt * 1.5); }
  const k = 1 - Math.exp(-dt * 3.2); cam.tx = lerp(cam.tx, tx, k); cam.ty = lerp(cam.ty, ty, k);
  const d = cam.dist, cx = cam.tx, cz = cam.ty;
  // physics (x,y,z) -> scene (x,z,-y); the camera sits on the near side (physics y < 0)
  camera.position.set(cx + Math.sin(yaw) * d * Math.cos(pitch), cz + Math.sin(pitch) * d + .2, Math.cos(yaw) * d * Math.cos(pitch) * 1);
  camera.lookAt(cx, cz + .2, 0);
  camera.fov = 38; camera.aspect = canvas.clientWidth / canvas.clientHeight; camera.updateProjectionMatrix();
  sun.position.set(cx + 14, cz + 16, 9); sun.target.position.set(cx, cz, 0); sun.target.updateMatrixWorld();
  sky.position.copy(camera.position);
}

// ------------------------------------------------------------------ HUD
const legend = $("#legend");
SPN.forEach((n, i) => { const d = document.createElement("div"); d.className = "sp"; d.innerHTML = `<div class="dot" style="background:${SPC[i]};width:14px;height:14px"></div><span>${i < 4 ? i * 2 : "8+"}</span>`; d.title = `${n}: ${i < 4 ? i * 2 : "8 or more"} legs`; legend.appendChild(d); });
const mapBar = $("#mapBar");
zones.forEach(z => { const i = document.createElement("i"); i.style.width = ((z.b - z.a) / CL * 100) + "%"; i.style.background = "#" + z.c.getHexString(); mapBar.appendChild(i); });
const dotsEl = document.createElement("div"); dotsEl.className = "dots"; mapBar.appendChild(dotsEl);
const recEl = document.createElement("div"); recEl.className = "rec"; dotsEl.appendChild(recEl);
const dotEls = []; for (let i = 0; i < 8; i++) { const b = document.createElement("b"); dotsEl.appendChild(b); dotEls.push(b); }
$("#genT").textContent = "/ " + (NG - 1);
function updateHud() {
  $("#genN").textContent = gen;
  const sp = P.gens[gen].species, tot = sp.reduce((a, b) => a + b, 0) || 1;
  [...legend.children].forEach((el, i) => { const sh = sp[i] / tot, s = 8 + Math.sqrt(sh) * 30; const d = el.firstChild; d.style.width = d.style.height = s + "px"; el.style.opacity = sp[i] ? 1 : .25; });
  racers.forEach((r, i) => { dotEls[i].style.background = SPC[r.m.s]; dotEls[i].style.display = "block"; }); for (let i = racers.length; i < 8; i++) dotEls[i].style.display = "none";
}

// ------------------------------------------------------------------ the generation strip: distance reached by every creature, generation after generation
const strip = $("#strip"), cs = $("#cs"), tip = $("#tip");
const thumbs = {}; let thumbsReady = false;
async function makeThumbs() {
  const tr = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true }); tr.setSize(150, 100); tr.setPixelRatio(2); tr.outputEncoding = THREE.sRGBEncoding; tr.toneMapping = THREE.ACESFilmicToneMapping;
  const ts = new THREE.Scene(), tc = new THREE.PerspectiveCamera(30, 1.5, .1, 50); ts.add(new THREE.HemisphereLight(0xffffff, 0x8a7a60, 1.0)); const dl = new THREE.DirectionalLight(0xffffff, 2.2); dl.position.set(3, 6, 5); ts.add(dl);
  const TW = new THREE.Group(); TW.rotation.x = -Math.PI / 2; ts.add(TW);
  const want = new Set(P.gens.map(g => g.ids[0]));
  for (const id of want) {
    const cr = buildCreature(id, { thumb: true }); const m = C[id], nb = m.nb;
    for (let b = 0; b < nb; b++) { const g = cr.bodies[b], r = m.rest, k = b * 3, q = nb * 3 + b * 4; g.position.set(r[k], r[k + 1], r[k + 2]); g.quaternion.set(r[q + 1], r[q + 2], r[q + 3], r[q]); }
    TW.add(cr.root); cr.root.updateMatrixWorld(true);
    const bb = new THREE.Box3().setFromObject(cr.root), c = bb.getCenter(new THREE.Vector3()), s = bb.getSize(new THREE.Vector3()), R = Math.max(s.x, s.y, s.z) * 1.35 + .1;
    tc.position.set(c.x + R * 1.25, c.y + R * .45, c.z + R * 1.9); tc.lookAt(c.x, c.y, c.z);
    tr.render(ts, tc); const img = new Image(); img.src = tr.domElement.toDataURL("image/png"); thumbs[id] = img; TW.remove(cr.root); cr.mats.forEach(mm => mm.dispose());
  }
  tr.dispose(); thumbsReady = true; drawStrip();
}
function stripLayout() { const r = cs.getBoundingClientRect(); return { w: r.width, h: r.height, x0: 22, x1: r.width - 16, ty: 8, th: 52, cy0: 66, cy1: r.height - 20 }; }
const YMAX = Math.min(CL, Math.max(8, Math.max(...P.gens.map(g => g.record)) * 1.18));
const gx = (L, g) => L.x0 + (NG > 1 ? g / (NG - 1) : .5) * (L.x1 - L.x0), gy = (L, d) => L.cy1 - clamp(d / YMAX, 0, 1) * (L.cy1 - L.cy0);
function css(n) { return getComputedStyle(document.documentElement).getPropertyValue(n).trim(); }
function drawStrip() {
  const d = Math.min(window.devicePixelRatio || 1, 2), r = cs.getBoundingClientRect(); if (r.width < 10) return; cs.width = r.width * d; cs.height = r.height * d; const g = cs.getContext("2d"); g.setTransform(d, 0, 0, d, 0, 0);
  const L = stripLayout(); g.clearRect(0, 0, L.w, L.h);
  // the course as horizontal bands, so a bar that reaches a colour has crossed that obstacle
  zones.forEach(z => { g.fillStyle = "#" + z.c.getHexString(); g.globalAlpha = .30; const y0 = gy(L, z.b), y1 = gy(L, z.a); g.fillRect(L.x0 - 6, y0, L.x1 - L.x0 + 12, y1 - y0); });
  g.globalAlpha = 1; const ink = css("--ink"), acc = css("--acc"), line = css("--line");
  // finish line
  g.strokeStyle = acc; g.globalAlpha = .55; g.setLineDash([3, 4]); g.beginPath(); g.moveTo(L.x0 - 6, gy(L, FIN)); g.lineTo(L.x1 + 6, gy(L, FIN)); g.stroke(); g.setLineDash([]); g.globalAlpha = 1;
  // each creature of each generation (the best eight) as a dot at the distance it reached
  P.gens.forEach((gd, gi) => { gd.progress.slice(0, 8).forEach((p, k) => { const id = gd.ids[k], s = C[id] ? C[id].s : 0; g.fillStyle = SPC[s]; g.globalAlpha = gi === gen ? 1 : .6; g.beginPath(); g.arc(gx(L, gi), gy(L, p + 1.0), gi === gen ? 3.4 : 2.1, 0, 7); g.fill(); }); });
  g.globalAlpha = 1;
  // record line
  g.strokeStyle = ink; g.lineWidth = 1.6; g.beginPath(); P.gens.forEach((gd, gi) => { const x = gx(L, gi), y = gy(L, gd.record); gi ? g.lineTo(x, y) : g.moveTo(x, y); }); g.stroke();
  // portraits of the champion every so often
  if (thumbsReady) { let lastX = -99; P.gens.forEach((gd, gi) => { const x = gx(L, gi); if (x - lastX >= 70 || gi === NG - 1 || gi === 0) { const im = thumbs[gd.ids[0]]; if (im && im.complete) { g.globalAlpha = gi === gen ? 1 : .92; g.drawImage(im, clamp(x - 33, 2, L.w - 68), L.ty - 2, 66, 44); g.globalAlpha = 1; } lastX = x; } }); }
  // playhead
  const px = gx(L, gen); g.strokeStyle = acc; g.lineWidth = 2; g.beginPath(); g.moveTo(px, L.cy0 - 4); g.lineTo(px, L.cy1 + 6); g.stroke(); g.fillStyle = acc; g.beginPath(); g.arc(px, L.cy1 + 6, 4, 0, 7); g.fill();
}
function stripGen(e) { const r = cs.getBoundingClientRect(), L = stripLayout(); return clamp(Math.round((e.clientX - r.left - L.x0) / (L.x1 - L.x0) * (NG - 1)), 0, NG - 1); }
let scrub = false;
strip.addEventListener("pointerdown", e => { scrub = true; strip.setPointerCapture(e.pointerId); startGen(stripGen(e)); playing = true; });
strip.addEventListener("pointermove", e => { const g = stripGen(e), r = strip.getBoundingClientRect(), L = stripLayout(); tip.style.left = (gx(L, g)) + "px"; tip.style.top = (gy(L, P.gens[g].record)) + "px"; tip.textContent = `gen ${g} · ${P.gens[g].record.toFixed(1)} m`; tip.style.opacity = 1; if (scrub && g !== gen) startGen(g); });
strip.addEventListener("pointerup", () => scrub = false); strip.addEventListener("pointerleave", () => tip.style.opacity = 0);

// ------------------------------------------------------------------ controls
const PLAY = '<svg viewBox="0 0 24 24" width="18" height="18"><path d="M7 4.5v15l13-7.5z" fill="currentColor"/></svg>', PAUSE = '<svg viewBox="0 0 24 24" width="18" height="18"><rect x="6" y="4.5" width="4" height="15" rx="1" fill="currentColor"/><rect x="14" y="4.5" width="4" height="15" rx="1" fill="currentColor"/></svg>';
const setPlay = v => { playing = v; $("#bPlay").innerHTML = playing ? PAUSE : PLAY; };
$("#bPlay").onclick = () => setPlay(!playing); setPlay(true);
$("#bPrev").onclick = () => startGen(gen - 1); $("#bNext").onclick = () => startGen(gen + 1);
const spd = $("#bSpeed"); const showSpeed = () => { spd.textContent = fast ? "fast" : "1×"; spd.classList.toggle("on", fast); }; spd.onclick = () => { fast = !fast; store.set("ev_fast", fast ? "1" : "0"); showSpeed(); }; showSpeed();
$("#bView").onclick = () => { view = view === "follow" ? "overview" : "follow"; if (view === "overview") cam.dist = 30; else cam.dist = 13; };
$("#bTheme").onclick = () => { nightTo = nightTo ? 0 : 1; store.set("ev_theme", nightTo ? "night" : "day"); };
addEventListener("keydown", e => { if (e.code === "Space") { e.preventDefault(); setPlay(!playing); } else if (e.key === "ArrowRight") startGen(gen + 1); else if (e.key === "ArrowLeft") startGen(gen - 1); else if (e.key === "o") $("#bView").click(); else if (e.key === "n") $("#bTheme").click(); });
function fit() { renderer.setSize(innerWidth, innerHeight, false); drawStrip(); }
addEventListener("resize", fit);

// ------------------------------------------------------------------ confetti and dust
function burst(x, y, z) {
  const n = 260, g = new THREE.BufferGeometry(), p = new Float32Array(n * 3), c = new Float32Array(n * 3), v = new Float32Array(n * 3), pal = ["#f3c76a", "#fff3d1", "#ee8458", "#7fc4b4", "#8fb2e6"].map(col);
  for (let i = 0; i < n; i++) { p[i * 3] = x; p[i * 3 + 1] = y; p[i * 3 + 2] = z + 2.4; const a = Math.random() * 6.283, s = 1.5 + Math.random() * 4; v[i * 3] = Math.cos(a) * s * .6; v[i * 3 + 1] = Math.sin(a) * s; v[i * 3 + 2] = 2 + Math.random() * 5; const cc = pal[i % pal.length]; c[i * 3] = cc.r; c[i * 3 + 1] = cc.g; c[i * 3 + 2] = cc.b; }
  g.setAttribute("position", new THREE.BufferAttribute(p, 3)); g.setAttribute("color", new THREE.BufferAttribute(c, 3));
  if (confetti.pts) W.remove(confetti.pts);
  confetti.pts = new THREE.Points(g, new THREE.PointsMaterial({ size: .12, vertexColors: true, transparent: true, depthWrite: false })); confetti.pts.frustumCulled = false; confetti.vel = v; confetti.life = 3.2; W.add(confetti.pts);
}
const dust = (() => { const n = 260, g = new THREE.BufferGeometry(), p = new Float32Array(n * 3); for (let i = 0; i < n; i++) { p[i * 3] = (Math.random() - .5) * 30; p[i * 3 + 1] = Math.random() * 6; p[i * 3 + 2] = (Math.random() - .5) * 18; }
  g.setAttribute("position", new THREE.BufferAttribute(p, 3)); const m = new THREE.Points(g, new THREE.PointsMaterial({ size: .05, color: 0xfff1cf, transparent: true, opacity: .5, depthWrite: false })); m.frustumCulled = false; scene.add(m); return m; })();

// ------------------------------------------------------------------ main loop
const loadingEl = $("#loading");
function frame(dt) {
  if (Math.abs(night - nightTo) > .002) { night += Math.sign(nightTo - night) * Math.min(Math.abs(nightTo - night), dt / .9); applyTheme(night); drawStrip(); }
  const sp = fast ? Math.max(1, dur / 7) : 1;
  if (playing) { T += dt * sp; idle += dt; }
  let alive = 0, doneCount = 0;
  racers.forEach((r, k) => {
    const m = r.m, f = Math.min(T * FPS, m.nf - 1), off = r.lane;
    setPose(r.cr, f, off); r.x = rootX(r.cr, f); r.z = hAt(r.x) + .35;
    r.trail.geometry.setDrawRange(0, Math.max(2, Math.floor(f) + 1));
    const fin = T * FPS >= m.nf - 1;
    if (fin && !r.done) { r.done = true; r.doneT = T; endMarks(r); if (m.fin) { finishNow(r); } }
    if (r.done) { r.fade = clamp((T - r.doneT) / 1.2, 0, 1); const mats = r.cr.mats; for (const mt of mats) { mt.emissiveIntensity = lerp(glowK * 1.15, 0, r.fade); } r.cr.root.traverse(o => { }); } else { for (const mt of r.cr.mats) mt.emissiveIntensity = glowK * 1.15; alive++; }
    if (r.done) doneCount++;
    const dotEl = dotEls[k]; if (dotEl) { dotEl.style.left = clamp(r.x / CL, 0, 1) * 100 + "%"; dotEl.style.opacity = r.done ? .45 : 1; }
  });
  const lead = racers.reduce((a, r) => Math.max(a, r.x), 0); $("#dist").textContent = Math.max(0, lead - 1).toFixed(1);
  recEl.style.left = clamp((P.gens[gen].record) / CL, 0, 1) * 100 + "%";
  finish.userData.glow.material.opacity = (.35 + .15 * Math.sin(performance.now() / 500)) * (1 - glowK * .1) + glowK * .2; finish.userData.tape.material.opacity = 0;
  flags.forEach(f => { const c = f.obj.userData.cloth; c.rotation.z = Math.sin(performance.now() / 380 + f.x) * .12; });
  if (confetti.pts && confetti.life > 0) { confetti.life -= dt; const p = confetti.pts.geometry.attributes.position.array, v = confetti.vel; for (let i = 0; i < p.length / 3; i++) { v[i * 3 + 2] -= 9 * dt; p[i * 3] += v[i * 3] * dt; p[i * 3 + 1] += v[i * 3 + 1] * dt; p[i * 3 + 2] += v[i * 3 + 2] * dt; if (p[i * 3 + 2] < 0.05) { p[i * 3 + 2] = .05; v[i * 3 + 2] *= -.2; v[i * 3] *= .6; v[i * 3 + 1] *= .6; } } confetti.pts.geometry.attributes.position.needsUpdate = true; confetti.pts.material.opacity = clamp(confetti.life, 0, 1); }
  // next generation once everyone has stopped
  if (playing && racers.length && doneCount === racers.length && T - Math.max(...racers.map(r => r.doneT)) > (fast ? .9 : 1.6)) { if (gen < NG - 1) startGen(gen + 1); else { setPlay(false); } }
  updateCamera(dt);
  dust.position.set(cam.tx, 0, 0); const dp = dust.geometry.attributes.position.array; for (let i = 0; i < dp.length; i += 3) { dp[i] += dt * .15; dp[i + 1] += Math.sin(performance.now() / 1500 + i) * dt * .05; if (dp[i] > 15) dp[i] = -15; } dust.geometry.attributes.position.needsUpdate = true; dust.rotation.x = -Math.PI / 2;
  renderer.render(scene, camera);
}
function finishNow(r) { burst(r.x, r.lane, hAt(r.x)); }
let last = performance.now();
const st = { manual: false };
function loop(now) { const dt = Math.min((now - last) / 1000, .1); last = now; if (!st.manual) frame(dt); requestAnimationFrame(loop); }

fit(); applyTheme(night); startGen(0);
loadingEl.classList.add("done"); setTimeout(() => loadingEl.remove(), 900);
makeThumbs();
window.__ev = { st, startGen, frame, get T() { return T; }, set T(v) { T = v; }, setView(v) { view = v; }, cam, setNight(v) { night = nightTo = v ? 1 : 0; applyTheme(night); }, setPlaying: setPlay, get gen() { return gen; }, P, renderer, scene, camera, racers, setFast(v) { fast = v; showSpeed(); } };
requestAnimationFrame(loop);
})().catch(e => { console.error(e); const l = document.getElementById("loading"); if (l) l.innerHTML = "<div><b>Could not start</b>" + String(e && e.message || e) + "</div>"; });
