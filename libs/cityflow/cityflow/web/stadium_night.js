"use strict";
(async function () {
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const P = JSON.parse(document.getElementById("payload").textContent);
const KDT = P.kdt, WIN = P.win, DU = P.delta_unit, WARM = P.params.warmup;
const TMAX = Math.floor((P.params.duration - WARM - 30) / 300) * 300;
const WHISTLE = 21 * 60 + 30;                       // final whistle 21:30
const fmt = n => Math.round(n).toLocaleString("en-US");
const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
const lerp = (a, b, t) => a + (b - a) * t;
const ease = t => t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
const hex = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255);
const mixc = (a, b, t) => a.map((v, i) => lerp(v, b[i], t));
const store = { get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }, set(k, v) { try { localStorage.setItem(k, v); } catch (e) {} } };

// ------------------------------------------------------------------ binary packs
async function unpack(o) {
  const bin = Uint8Array.from(atob(o.data), c => c.charCodeAt(0));
  const ds = new DecompressionStream("gzip");
  const buf = await new Response(new Blob([bin]).stream().pipeThrough(ds)).arrayBuffer();
  const T = { i2: Int16Array, u1: Uint8Array, u2: Uint16Array, u4: Uint32Array, f4: Float32Array, i4: Int32Array };
  const out = {};
  for (const k in o.head) { const [dt, off, n] = o.head[k]; out[k] = new T[dt](buf, off, n); }
  return out;
}

// ------------------------------------------------------------------ palettes
const mk = o => { const r = {}; for (const k in o) r[k] = Array.isArray(o[k]) ? o[k].map(x => typeof x === "string" ? hex(x) : x) : (typeof o[k] === "string" && o[k][0] === "#" ? hex(o[k]) : o[k]); return r; };
const PAL = {
  day: mk({ bg: "#ece8dc", ground: "#e7e3d5", water: "#b7cddb", park: "#cbd9b8", wood: "#bdcfac", field: "#dedfc3", paved: "#d8d3c5",
    roadMinor: "#fbf9f3", roadMajor: "#fffdf7", casing: "#c9c3b2", lot: "#d2cdbf",
    use: ["#d5ccba", "#d8cbb3", "#e0c6ab", "#c2cad6", "#cdc9be", "#d8baa5", "#f1ece0", "#dcd5c6", "#8f8a7c", "#c58c78"],
    sun: [.5, .78, .38], sunCol: [.46, .43, .38], amb: [.56, .57, .6], night: 0 }),
  night: mk({ bg: "#090c11", ground: "#0c1117", water: "#0b1a26", park: "#0e1a16", wood: "#0c1713", field: "#101817", paved: "#131a22",
    roadMinor: "#2f3a4a", roadMajor: "#3f4c63", casing: "#090c11", lot: "#171e28",
    use: ["#222836", "#262d3d", "#30364a", "#2a3346", "#232a35", "#333345", "#3b4356", "#6a7488", "#8a93a5", "#2c4a78"],
    sun: [-.35, .8, .45], sunCol: [.3, .38, .6], amb: [.78, .84, 1.0], night: 1 })
};
const PCOL = { baseline: "#8e897a", staged: "#4f9d8f", oneway: "#d4a03a", relief: "#5b8fd6", shuttle: "#d9724a", playbook: "#c2587a" };
const MODECOL = { car: "#d9724a", shuttle: "#5b8fd6", transit: "#4f9d8f", walk: "#d4a03a" };
const MODENAME = { car: "Drive", shuttle: "Shuttle bus", transit: "Metro", walk: "Walk" };

// ------------------------------------------------------------------ renderer and scene
const canvas = $("#gl");
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
const scene = new THREE.Scene();
scene.fog = new THREE.FogExp2(0x000000, 0.0001);
const camera = new THREE.PerspectiveCamera(30, 1, 10, 20000);
const U = {                                       // uniforms shared by the custom materials
  uH: { value: 1 }, uSun: { value: new THREE.Vector3() }, uSunCol: { value: new THREE.Vector3() }, uAmb: { value: new THREE.Vector3() },
  uFog: { value: new THREE.Color() }, uFogDen: { value: 0.0002 }, uNight: { value: 1 }, uUse: { value: Array.from({ length: 10 }, () => new THREE.Vector3()) },
  uRoadA: { value: new THREE.Vector3() }, uRoadB: { value: new THREE.Vector3() }, uCase: { value: new THREE.Vector3() }, uFill: { value: 1 },
  uRatio: { value: null }, uTexW: { value: 1024 }, uAmber: { value: new THREE.Vector3(.88, .66, .18) }, uRed: { value: new THREE.Vector3(.9, .33, .24) }
};
const v3 = (u, a) => u.value.set(a[0], a[1], a[2]);

const BLOCK_VS = `
uniform float uH; attribute float use; attribute float win; attribute float rnd;
varying vec3 vN; varying vec3 vW; varying float vU; varying float vWin; varying float vR; varying float vD;
void main(){ vec3 p=position; vW=position; p.y*=uH; vN=normal; vU=use; vWin=win; vR=rnd;
 vec4 mv=modelViewMatrix*vec4(p,1.0); vD=-mv.z; gl_Position=projectionMatrix*mv; }`;
const BLOCK_FS = `
precision highp float;
uniform vec3 uSun,uSunCol,uAmb,uFog,uUse[10]; uniform float uNight,uFogDen,uH,uFill;
varying vec3 vN; varying vec3 vW; varying float vU; varying float vWin; varying float vR; varying float vD;
float hash(vec2 p){ return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453); }
void main(){
 vec3 n=normalize(vN); vec3 base=uUse[int(vU+.5)];
 float ndl=max(dot(n,normalize(uSun)),0.0);
 vec3 lit=base*(uAmb+uSunCol*ndl+0.12*max(n.y,0.0));
 vec3 col=mix(base,lit,uH)*(0.9+0.2*vR)*step(vU,5.5)+mix(base,lit,uH)*(1.0-step(vU,5.5));
 float wall=step(abs(n.y),0.5);
 if(wall>0.5 && vWin>0.0){
   float a=(vW.x*abs(n.z)+vW.z*abs(n.x))/3.1, b=vW.y/3.4;
   vec2 cell=floor(vec2(a,b)); float h=hash(cell+vR*41.0);
   vec2 f=fract(vec2(a,b)); float inWin=step(0.2,f.x)*step(f.x,0.8)*step(0.28,f.y)*step(f.y,0.78);
   float on=step(0.58,h)*inWin*smoothstep(2.0,5.0,vW.y);
   col=mix(col,col*0.8+vec3(0.02,0.04,0.07),(1.0-uNight)*inWin*0.55*uH);
   col+=vec3(1.0,0.78,0.45)*on*uNight*(0.55+0.7*hash(cell+3.7))*uH*vWin;
   col*=mix(0.78,1.0,smoothstep(0.0,10.0,vW.y));
 }
 if(vWin>1.5 && vWin<2.5 && vU>8.5){ col=mix(col,col*1.0+vec3(0.9,0.75,0.55)*0.55,uNight*uFill); }
 if(vWin>2.5){ col=mix(col,vec3(1.0,0.94,0.78)*1.7,uNight*uFill); }
 float fg=1.0-exp(-pow(vD*uFogDen,2.0)); col=mix(col,uFog,fg);
 gl_FragColor=vec4(col,1.0);
}`;
const blockMat = new THREE.ShaderMaterial({ vertexShader: BLOCK_VS, fragmentShader: BLOCK_FS, uniforms: U, side: THREE.DoubleSide });

const ROAD_VS = `
attribute vec3 rd; varying vec3 vRd; varying float vD;
void main(){ vRd=rd; vec4 mv=modelViewMatrix*vec4(position,1.0); vD=-mv.z; gl_Position=projectionMatrix*mv; }`;
const ROAD_FS = `
precision highp float;
uniform sampler2D uRatio; uniform float uTexW,uNight,uFogDen; uniform vec3 uRoadA,uRoadB,uCase,uFog,uAmber,uRed;
varying vec3 vRd; varying float vD;
void main(){
 float seg=vRd.x, side=vRd.y, cls=vRd.z;
 vec4 t=texture2D(uRatio,vec2((seg+0.5)/uTexW,0.5));
 float r=side>0.0?t.r:t.g;
 vec3 base=mix(uRoadA,uRoadB,cls);
 float edge=smoothstep(0.82,1.0,abs(side));
 float c=clamp((0.78-r)/0.62,0.0,1.0)*step(r,0.99);
 vec3 jam=c<0.5?mix(uAmber*0.9,uAmber,c*2.0):mix(uAmber,uRed,(c-0.5)*2.0);
 vec3 col=mix(base,jam*(1.0+0.25*uNight),smoothstep(0.02,0.22,c));
 col=mix(col,uCase,edge*0.85);
 float mid=smoothstep(0.07,0.0,abs(side))*(1.0-smoothstep(0.02,0.22,c))*0.16;
 col=mix(col,uCase,mid);
 float fg=1.0-exp(-pow(vD*uFogDen,2.0)); col=mix(col,uFog,fg);
 gl_FragColor=vec4(col,1.0);
}`;
const roadMat = new THREE.ShaderMaterial({ vertexShader: ROAD_VS, fragmentShader: ROAD_FS, uniforms: U, depthTest: false, depthWrite: false, side: THREE.DoubleSide });

const flat = (c, order) => { const m = new THREE.MeshBasicMaterial({ color: c, depthTest: false, depthWrite: false, fog: true }); m.userData.order = order; return m; };
const groundMat = flat(0x000000, 0), areaMats = {}, lotMat = flat(0x000000, 3);
for (const k of ["water", "park", "wood", "field", "paved"]) areaMats[k] = flat(0x000000, 1);
const AKIND = ["water", "park", "wood", "field", "paved"];

// ground
const ground = new THREE.Mesh(new THREE.PlaneGeometry(60000, 60000).rotateX(-Math.PI / 2), groundMat);
ground.renderOrder = 0; scene.add(ground);

const X = (x, y, h = 0) => [x, h, -y];               // map (east, north, up) -> three

function triangulate(poly) {
  const pts = poly.map(p => new THREE.Vector2(p[0], p[1]));
  const idx = THREE.ShapeUtils.triangulateShape(pts, []);
  return idx;
}
function flatMesh(polys, mat, y, order) {
  const pos = [];
  for (const poly of polys) for (const t of triangulate(poly)) for (const i of t) pos.push(poly[i][0], y, -poly[i][1]);
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  const m = new THREE.Mesh(g, mat); m.renderOrder = order; m.frustumCulled = false; scene.add(m); return m;
}

// ------------------------------------------------------------------ geometry builders
class Block {
  constructor() { this.p = []; this.n = []; this.u = []; this.w = []; this.r = []; }
  tri(a, b, c, n, use, win, rnd) { for (const v of [a, b, c]) { this.p.push(v[0], v[1], v[2]); this.n.push(n[0], n[1], n[2]); this.u.push(use); this.w.push(win); this.r.push(rnd); } }
  quad(a, b, c, d, n, use, win, rnd) { this.tri(a, b, c, n, use, win, rnd); this.tri(a, c, d, n, use, win, rnd); }
  poly(pts, h, use, rnd, win = 1) {                         // extruded polygon in map coordinates
    let A = 0; for (let i = 0; i < pts.length; i++) { const q = pts[(i + 1) % pts.length]; A += pts[i][0] * q[1] - q[0] * pts[i][1]; }
    if (A < 0) pts = pts.slice().reverse();
    for (let i = 0; i < pts.length; i++) {
      const a = pts[i], b = pts[(i + 1) % pts.length], dx = b[0] - a[0], dy = b[1] - a[1], L = Math.hypot(dx, dy);
      if (L < 0.2) continue;
      const n = [dy / L, 0, -(-dx / L)];                       // outward normal (right of travel) in three coordinates
      this.quad(X(a[0], a[1], 0), X(b[0], b[1], 0), X(b[0], b[1], h), X(a[0], a[1], h), [dy / L, 0, dx / L], use, win, rnd);
    }
    for (const t of triangulate(pts)) this.tri(X(pts[t[0]][0], pts[t[0]][1], h), X(pts[t[1]][0], pts[t[1]][1], h), X(pts[t[2]][0], pts[t[2]][1], h), [0, 1, 0], use, 0, rnd);
  }
  strip(ring, sIn, hIn, sOut, hOut, use, win, up, rnd = 0) {   // loft between two scaled copies of the outline
    const N = ring.length;
    for (let i = 0; i < N; i++) {
      const a = ring[i], b = ring[(i + 1) % N];
      const a0 = X(a[0] * sIn, a[1] * sIn, hIn), b0 = X(b[0] * sIn, b[1] * sIn, hIn), a1 = X(a[0] * sOut, a[1] * sOut, hOut), b1 = X(b[0] * sOut, b[1] * sOut, hOut);
      const e1 = [b0[0] - a0[0], b0[1] - a0[1], b0[2] - a0[2]], e2 = [a1[0] - a0[0], a1[1] - a0[1], a1[2] - a0[2]];
      let n = [e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0]];
      const l = Math.hypot(...n) || 1; n = n.map(v => v / l);
      if (up * (n[1] + (sOut > sIn ? 0 : 0)) < 0 && Math.abs(n[1]) > 0.2) n = n.map(v => -v);
      if (Math.abs(n[1]) <= 0.2) { const mx = (a[0] + b[0]) / 2, my = (a[1] + b[1]) / 2; const o = [mx, 0, -my]; if ((n[0] * o[0] + n[2] * o[2]) * up < 0) n = n.map(v => -v); }
      this.quad(a0, b0, b1, a1, n, use, win, rnd);
    }
  }
  box(cx, cy, w, d, h0, h1, use, win, rot = 0) {
    const c = Math.cos(rot), s = Math.sin(rot), pts = [[-w / 2, -d / 2], [w / 2, -d / 2], [w / 2, d / 2], [-w / 2, d / 2]].map(p => [cx + p[0] * c - p[1] * s, cy + p[0] * s + p[1] * c]);
    for (let i = 0; i < 4; i++) { const a = pts[i], b = pts[(i + 1) % 4], dx = b[0] - a[0], dy = b[1] - a[1], L = Math.hypot(dx, dy); this.quad(X(a[0], a[1], h0), X(b[0], b[1], h0), X(b[0], b[1], h1), X(a[0], a[1], h1), [dy / L, 0, dx / L], use, win, 0); }
    this.tri(X(pts[0][0], pts[0][1], h1), X(pts[1][0], pts[1][1], h1), X(pts[2][0], pts[2][1], h1), [0, 1, 0], use, win, 0);
    this.tri(X(pts[0][0], pts[0][1], h1), X(pts[2][0], pts[2][1], h1), X(pts[3][0], pts[3][1], h1), [0, 1, 0], use, win, 0);
  }
  mesh(order = 10) {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(this.p, 3)); g.setAttribute("normal", new THREE.Float32BufferAttribute(this.n, 3));
    g.setAttribute("use", new THREE.Float32BufferAttribute(this.u, 1)); g.setAttribute("win", new THREE.Float32BufferAttribute(this.w, 1)); g.setAttribute("rnd", new THREE.Float32BufferAttribute(this.r, 1));
    const m = new THREE.Mesh(g, blockMat); m.frustumCulled = false; m.renderOrder = order; return m;
  }
}

// ------------------------------------------------------------------ load static scene
const sp = await unpack(P.scene_pack), segp = await unpack(P.seg_pack);
{
  const B = new Block(); let o = 0, rng = 1;
  for (let i = 0; i < sp.bn.length; i++) {
    const n = sp.bn[i], pts = [];
    for (let k = 0; k < n; k++) pts.push([sp.bxy[(o + k) * 2] / 10, sp.bxy[(o + k) * 2 + 1] / 10]);
    o += n; rng = (rng * 16807) % 2147483647;
    B.poly(pts, sp.bh[i] * 0.5, sp.bu[i], (rng % 1000) / 1000);
  }
  const bm = B.mesh(10); scene.add(bm);
  let ao = 0; const groups = { water: [], park: [], wood: [], field: [], paved: [] };
  for (let i = 0; i < sp.an.length; i++) {
    const n = sp.an[i], pts = []; for (let k = 0; k < n; k++) pts.push([sp.axy[(ao + k) * 2] / 10, sp.axy[(ao + k) * 2 + 1] / 10]); ao += n;
    groups[AKIND[sp.ak[i]]].push(pts);
  }
  for (const k in groups) if (groups[k].length) flatMesh(groups[k], areaMats[k], 0.0, 1);
}
const S = P.stadium;
flatMesh(S.lots.map(l => l.poly), lotMat, 0, 3);

// segment table (shared by all plans)
const NSEG = segp.sn.length, segOff = new Uint32Array(NSEG + 1);
for (let i = 0; i < NSEG; i++) segOff[i + 1] = segOff[i] + segp.sn[i];
const segPts = i => { const a = [], o = segOff[i]; for (let k = 0; k < segp.sn[i]; k++) a.push([segp.sxy[(o + k) * 2] / 10, segp.sxy[(o + k) * 2 + 1] / 10]); return a; };
const segCache = new Array(NSEG);
function segData(i) {
  let d = segCache[i]; if (d) return d;
  const pts = segPts(i), cum = [0]; for (let k = 1; k < pts.length; k++) cum.push(cum[k - 1] + Math.hypot(pts[k][0] - pts[k - 1][0], pts[k][1] - pts[k - 1][1]));
  return (segCache[i] = { pts, cum, L: cum[cum.length - 1] || 1 });
}
const texW = Math.max(64, 1 << Math.ceil(Math.log2(NSEG + 1)));
const ratioArr = new Uint8Array(texW * 4);
const ratioTex = new THREE.DataTexture(ratioArr, texW, 1, THREE.RGBAFormat); ratioTex.minFilter = ratioTex.magFilter = THREE.NearestFilter; ratioTex.needsUpdate = true;
U.uRatio.value = ratioTex; U.uTexW.value = texW;

// ------------------------------------------------------------------ the stadium
const stadiumGroup = new THREE.Group(); scene.add(stadiumGroup);
let pitchMat, glowMat, beamMat, glowMesh, beams = [];
{
  const ring = S.outline.slice(); let cx = 0, cy = 0; // outline is centred on the stadium
  let a = 0, b = 0; for (const p of ring) { a = Math.max(a, Math.abs(p[0])); b = Math.max(b, Math.abs(p[1])); }
  const B = new Block();
  B.strip(ring, 1.0, 0, 1.0, 31, 6, 1, 1);                       // outer wall
  B.strip(ring, 0.98, 30, 0.56, 7, 9, 2, 1);                      // seating bowl
  B.strip(ring, 1.08, 33, 0.74, 33, 7, 0, 1);                     // roof ring (top)
  B.strip(ring, 0.74, 32.2, 1.08, 32.2, 7, 0, -1);                // roof underside, lit at night
  B.strip(ring, 1.08, 33, 1.08, 30.5, 7, 0, 1);                   // roof lip
  B.strip(ring, 0.74, 33, 0.74, 31, 7, 0, -1);
  B.strip(ring, 0.56, 7, 0.56, 0, 8, 0, -1);
  for (let k = 0; k < 6; k++) {
    const ang = k * Math.PI / 3 + Math.PI / 6, px = Math.cos(ang) * a * 1.2, py = Math.sin(ang) * b * 1.2;
    B.box(px, py, 2.2, 2.2, 0, 56, 8, 0); B.box(px, py, 9, 3, 56, 58.5, 8, 3, ang + Math.PI / 2);
    beams.push([px, py]);
  }
  const m = B.mesh(11); stadiumGroup.add(m);
  // pitch
  const cv = document.createElement("canvas"); cv.width = 512; cv.height = 320; const g = cv.getContext("2d");
  for (let i = 0; i < 12; i++) { g.fillStyle = i % 2 ? "#2f6f3f" : "#357a46"; g.fillRect(i * 512 / 12, 0, 512 / 12 + 1, 320); }
  g.strokeStyle = "rgba(255,255,255,.75)"; g.lineWidth = 3; g.strokeRect(14, 14, 484, 292); g.beginPath(); g.moveTo(256, 14); g.lineTo(256, 306); g.stroke();
  g.beginPath(); g.arc(256, 160, 44, 0, 7); g.stroke(); g.strokeRect(14, 90, 70, 140); g.strokeRect(428, 90, 70, 140);
  const tex = new THREE.CanvasTexture(cv); tex.anisotropy = 4;
  const geo = new THREE.PlaneGeometry(a * 0.74, b * 0.74).rotateX(-Math.PI / 2); // slightly smaller than the opening
  pitchMat = new THREE.MeshBasicMaterial({ map: tex, depthTest: false, depthWrite: false });
  const pitch = new THREE.Mesh(geo, pitchMat); pitch.position.y = 0.3; pitch.renderOrder = 4; stadiumGroup.add(pitch);
  const trackMat = new THREE.MeshBasicMaterial({ color: 0x1d3a2a, depthTest: false, depthWrite: false });
  const track = new THREE.Mesh(new THREE.CircleGeometry(1, 48).rotateX(-Math.PI / 2).scale(a * 0.6, 1, b * 0.6), trackMat); track.renderOrder = 3.5; stadiumGroup.add(track);
  // floodlight spill on the ground and light beams
  const gc = document.createElement("canvas"); gc.width = gc.height = 256; const gg = gc.getContext("2d");
  const gr = gg.createRadialGradient(128, 128, 0, 128, 128, 128); gr.addColorStop(0, "rgba(255,226,170,.85)"); gr.addColorStop(.35, "rgba(255,200,130,.32)"); gr.addColorStop(1, "rgba(255,190,120,0)");
  gg.fillStyle = gr; gg.fillRect(0, 0, 256, 256);
  const gt = new THREE.CanvasTexture(gc);
  glowMat = new THREE.MeshBasicMaterial({ map: gt, transparent: true, blending: THREE.AdditiveBlending, depthTest: false, depthWrite: false, opacity: 0 });
  glowMesh = new THREE.Mesh(new THREE.PlaneGeometry(1, 1).rotateX(-Math.PI / 2).scale(Math.max(a, b) * 3.6, 1, Math.max(a, b) * 3.6), glowMat); glowMesh.position.y = 0.4; glowMesh.renderOrder = 5; stadiumGroup.add(glowMesh);
  beamMat = new THREE.MeshBasicMaterial({ color: 0xffe8b8, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide });
  for (const [px, py] of beams) {
    const len = Math.hypot(px, py) * 0.9 + 40, geo = new THREE.ConeGeometry(34, 1, 18, 1, true);
    const c = new THREE.Mesh(geo, beamMat); c.renderOrder = 20;
    const head = new THREE.Vector3(px, 57, -py), tgt = new THREE.Vector3(px * 0.2, 0, -py * 0.2), d = tgt.clone().sub(head), L = d.length();
    c.scale.set(1, L, 1); c.position.copy(head.clone().add(tgt).multiplyScalar(.5)); c.quaternion.setFromUnitVectors(new THREE.Vector3(0, -1, 0), d.normalize()); c.userData.beam = 1; stadiumGroup.add(c);
  }
}

// ------------------------------------------------------------------ plan state
let plan = null, planKey = null, cur = null, roadMesh = null, segUsed = [];
const planCache = {};
const vehGeo = new THREE.BoxGeometry(1, 1, 1).translate(0, .5, 0);
const MAXV = 14000;
const carMesh = new THREE.InstancedMesh(vehGeo, new THREE.MeshBasicMaterial({ fog: true }), MAXV); carMesh.frustumCulled = false; carMesh.renderOrder = 12; carMesh.count = 0; scene.add(carMesh);
const busMesh = new THREE.InstancedMesh(vehGeo, new THREE.MeshBasicMaterial({ fog: true }), 80); busMesh.frustumCulled = false; busMesh.renderOrder = 12; busMesh.count = 0; scene.add(busMesh);
const parkMesh = new THREE.InstancedMesh(vehGeo, new THREE.MeshBasicMaterial({ fog: true }), MAXV); parkMesh.frustumCulled = false; parkMesh.renderOrder = 9; parkMesh.count = 0; scene.add(parkMesh);
function softTex() { const c = document.createElement("canvas"); c.width = c.height = 64; const g = c.getContext("2d"), r = g.createRadialGradient(32, 32, 0, 32, 32, 32); r.addColorStop(0, "rgba(255,255,255,1)"); r.addColorStop(.3, "rgba(255,255,255,.5)"); r.addColorStop(1, "rgba(255,255,255,0)"); g.fillStyle = r; g.fillRect(0, 0, 64, 64); return new THREE.CanvasTexture(c); }
const dotTex = softTex();
const lampGeo = new THREE.BufferGeometry(), lampPos = new Float32Array(MAXV * 2 * 3), lampCol = new Float32Array(MAXV * 2 * 3);
lampGeo.setAttribute("position", new THREE.BufferAttribute(lampPos, 3)); lampGeo.setAttribute("color", new THREE.BufferAttribute(lampCol, 3)); lampGeo.setDrawRange(0, 0);
const lampMat = new THREE.PointsMaterial({ size: 16, map: dotTex, vertexColors: true, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, sizeAttenuation: true, opacity: 0 });
const lamps = new THREE.Points(lampGeo, lampMat); lamps.frustumCulled = false; lamps.renderOrder = 21; scene.add(lamps);
const walkGeo = new THREE.BufferGeometry(), WMAX = 12000, walkPos = new Float32Array(WMAX * 3), walkCol = new Float32Array(WMAX * 3);
walkGeo.setAttribute("position", new THREE.BufferAttribute(walkPos, 3)); walkGeo.setAttribute("color", new THREE.BufferAttribute(walkCol, 3)); walkGeo.setDrawRange(0, 0);
const walkMat = new THREE.PointsMaterial({ size: 5, map: dotTex, vertexColors: true, transparent: true, depthWrite: false, sizeAttenuation: true });
const walkPts = new THREE.Points(walkGeo, walkMat); walkPts.frustumCulled = false; walkPts.renderOrder = 13; scene.add(walkPts);

function buildRoads(pk) {
  if (roadMesh) { scene.remove(roadMesh); roadMesh.geometry.dispose(); }
  const E = pk.eseg.length, F = new Uint8Array(NSEG), Bk = new Uint8Array(NSEG), fe = new Int32Array(NSEG).fill(-1), be = new Int32Array(NSEG).fill(-1), cls = new Uint8Array(NSEG);
  for (let k = 0; k < E; k++) { const s = pk.eseg[k]; if (s === 65535) continue; cls[s] = Math.max(cls[s], pk.ecls[k]); if (pk.erev[k] === 0) { F[s] = Math.max(F[s], pk.elan[k]); fe[s] = k; } else { Bk[s] = Math.max(Bk[s], pk.elan[k]); be[s] = k; } }
  const LW = 3.5, pos = [], rd = [], idx = [], used = [], geo = new Array(NSEG);
  for (let s = 0; s < NSEG; s++) {
    if (!F[s] && !Bk[s]) continue;
    let wr, wl; if (F[s] && Bk[s]) { wr = F[s] * LW; wl = Bk[s] * LW; } else { wr = wl = (F[s] || Bk[s]) * LW / 2; }
    wr = Math.max(wr, 2.4); wl = Math.max(wl, 2.4);
    const { pts } = segData(s), n = pts.length, base = pos.length / 3, cf = cls[s] >= 3 ? 1 : cls[s] === 2 ? .6 : cls[s] === 1 ? .25 : 0;
    for (let i = 0; i < n; i++) {
      let dx = 0, dy = 0;
      if (i > 0) { const l = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]) || 1; dx += (pts[i][0] - pts[i - 1][0]) / l; dy += (pts[i][1] - pts[i - 1][1]) / l; }
      if (i < n - 1) { const l = Math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) || 1; dx += (pts[i + 1][0] - pts[i][0]) / l; dy += (pts[i + 1][1] - pts[i][1]) / l; }
      let l = Math.hypot(dx, dy); if (l < 1e-6) { dx = 1; dy = 0; l = 1; } dx /= l; dy /= l;
      const m = clamp(1 / Math.max(l / ((i > 0 && i < n - 1) ? 2 : 1), 0.5), 1, 1.8);
      const rx = dy, ry = -dx;                                   // right of travel
      for (const [off, side] of [[-wl * m, -1], [0, 0], [wr * m, 1]]) { pos.push(pts[i][0] + rx * off, 0.1, -(pts[i][1] + ry * off)); rd.push(s, side, cf); }
    }
    for (let i = 0; i < n - 1; i++) { const a = base + i * 3, b = a + 3; idx.push(a, b, a + 1, a + 1, b, b + 1, a + 1, b + 1, a + 2, a + 2, b + 1, b + 2); }
    used.push(s); geo[s] = { wr, wl, two: !!(F[s] && Bk[s]), F: F[s], B: Bk[s] };
  }
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("rd", new THREE.Float32BufferAttribute(rd, 3)); g.setIndex(idx);
  roadMesh = new THREE.Mesh(g, roadMat); roadMesh.renderOrder = 2; roadMesh.frustumCulled = false; scene.add(roadMesh);
  return { used, geo, fe, be };
}

async function loadPlan(key) {
  if (planCache[key]) return planCache[key];
  const [pkE, wkE] = P.plan_packs[key];
  const pk = await unpack(pkE), wk = await unpack(wkE);
  const N = pk.v_kind.length, nR = pk.r_off.length - 1, E = pk.eseg.length;
  // cumulative distance of each vehicle trajectory
  const S = new Float32Array(pk.deltas.length);
  for (let n = 0; n < N; n++) { let acc = 0; for (let j = pk.t_off[n]; j < pk.t_off[n + 1]; j++) { acc += pk.deltas[j] * DU; S[j] = acc; } }
  const rcum = new Array(nR);
  const rc = j => rcum[j] || (rcum[j] = (() => { const a = pk.r_off[j], b = pk.r_off[j + 1], c = new Float32Array(b - a + 1); for (let i = a; i < b; i++) c[i - a + 1] = c[i - a] + pk.elen[pk.r_edges[i]]; return c; })());
  // parked event cars: one slot per car inside its lot, picked at random
  const parked = [], lotCars = S.constructor === Float32Array ? P.stadium.lots.map(() => []) : [];
  for (let n = 0; n < N; n++) if (pk.v_tag[n] >= 1 && pk.v_tag[n] <= 8 && pk.v_kind[n] === 0) lotCars[pk.v_tag[n] - 1] && lotCars[pk.v_tag[n] - 1].push(n);
  const slots = new Float32Array(N * 3).fill(NaN); let rs = 7;
  const rnd = () => (rs = (rs * 16807) % 2147483647) / 2147483647;
  P.stadium.lots.forEach((l, li) => {
    const xs = l.poly.map(p => p[0]), ys = l.poly.map(p => p[1]), x0 = Math.min(...xs) + 4, x1 = Math.max(...xs) - 4, y0 = Math.min(...ys) + 5, y1 = Math.max(...ys) - 5, sl = [];
    const inside = (x, y) => { let c = false; for (let i = 0, j = l.poly.length - 1; i < l.poly.length; j = i++) { const a = l.poly[i], b = l.poly[j]; if ((a[1] > y) !== (b[1] > y) && x < (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0]) c = !c; } return c; };
    for (let x = x0; x <= x1; x += 3.0) for (let y = y0; y <= y1; y += 5.8) if (inside(x, y)) sl.push([x, y]);
    for (let i = sl.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [sl[i], sl[j]] = [sl[j], sl[i]]; }
    lotCars[li].forEach((n, i) => { const s = sl[i % Math.max(sl.length, 1)] || [(x0 + x1) / 2, (y0 + y1) / 2]; slots[n * 3] = s[0] + (i >= sl.length ? (rnd() - .5) * 2 : 0); slots[n * 3 + 1] = s[1]; slots[n * 3 + 2] = 1; });
  });
  const pr = { key, pk, wk, S, N, E, rc, slots, built: null, nWin: Math.ceil(P.params.duration / WIN) };
  return (planCache[key] = pr);
}

// walker endpoints
function walkEnds(wk) {
  const n = wk.p_ts.length, A = new Float32Array(n * 4);
  const gates = S.gates, lots = S.lots, tr = S.transit.filter(t => t.kind === "metro"), metro = tr[0] || S.transit[0];
  for (let i = 0; i < n; i++) {
    const g = gates[wk.p_gate[i]] || gates[0], k = wk.p_kind[i], u = wk.p_aux[i] / 255; let tx, ty;
    if (k === 2) { const l = lots[wk.p_aux[i]] || lots[0]; tx = l.x + (u - .5) * 26; ty = l.y + (((i * 37) % 100) / 100 - .5) * 26; }
    else if (k === 1) { tx = metro.x + (u - .5) * 14; ty = metro.y + (((i * 53) % 100) / 100 - .5) * 14; }
    else { const ang = Math.atan2(g.y, g.x) + (u - .5) * 2.1; tx = g.x + Math.cos(ang) * 420; ty = g.y + Math.sin(ang) * 420; }
    A[i * 4] = g.x * 1.0; A[i * 4 + 1] = g.y * 1.0; A[i * 4 + 2] = tx; A[i * 4 + 3] = ty;
  }
  return A;
}

// ------------------------------------------------------------------ playback state and UI
const st = { T: 0, playing: false, speed: 30, mix: 1, mixTo: 1, night: 1, nightTo: 1, panel: true, tab: 0, userYaw: -0.55, userPitch: 0.86, span: 1250, tx: 60, tz: 40, idle: true, hover: null };
try { const t = store.get("sn_theme"); if (t === "day") { st.night = st.nightTo = 0; } const m = store.get("sn_mode"); if (m === "2d") { st.mix = st.mixTo = 0; } } catch (e) {}
const order = P.order, plans = P.plans, baseM = plans.baseline ? plans.baseline.metrics : null;
const planBest = P.best;
$("#title").textContent = "Stadium Night";
$("#sub").textContent = `${fmt(S.attendance)} people leave ${S.name} at the final whistle. ${order.length} ways to get them home, replayed street by street.`;

function metricsRow(k) { return plans[k].metrics; }
function planCard(k) {
  const m = metricsRow(k), d = baseM ? baseM.clear90_min - m.clear90_min : 0;
  return `<button class="plan${k === planKey ? " on" : ""}" data-plan="${k}">${k === planBest ? '<span class="best">Best</span>' : ""}<div class="t"><span>${plans[k].title}</span><em class="${d < -0.5 ? "bad" : ""}">${k === "baseline" ? "reference" : (d >= 0 ? "−" : "+") + Math.abs(d).toFixed(0) + " min"}</em></div><div class="d">${plans[k].blurb}</div><div class="m"><span>90% home <b>${m.clear90_min.toFixed(0)} min</b></span><span>queue peak <b>${fmt(m.peak_queue)}</b></span><span>near arena <b>${m.near_speed_kmh.toFixed(0)} km/h</b></span></div></button>`;
}
function modeBar(k) {
  const mo = plans[k].modes, keys = Object.keys(mo);
  return `<div class="bar">${keys.map(m => `<span style="width:${mo[m] * 100}%;background:${MODECOL[m] || "#888"}"></span>`).join("")}</div><div class="keys">${keys.map(m => `<span><i style="background:${MODECOL[m] || "#888"}"></i>${MODENAME[m] || m} ${(mo[m] * 100).toFixed(0)}%</span>`).join("")}</div>`;
}
function renderPlans() {
  const k = planKey, c = plans[k].counts;
  $("#tab0").innerHTML = `<h2>Six ways to empty a stadium</h2><p>Pick a plan. The map replays it at ${fmt(S.attendance)} people, minute by minute. <b style="color:var(--evc)">Coloured cars</b> are fans leaving the car parks, <b style="color:var(--bus)">light blue</b> are shuttle buses, grey is the ordinary evening traffic.</p>
  <h3>How people leave under this plan</h3>${modeBar(k)}
  <div class="kv" style="margin-top:12px"><span>Cars from the car parks</span><b>${fmt(c.cars)}</b><span>Shuttle buses</span><b>${fmt(c.buses)}</b><span>Walking out</span><b>${fmt(c.walkers)}</b><span>Metro riders</span><b>${fmt(c.transit)}</b></div>
  <h3>Plans</h3><div class="plans">${order.map(planCard).join("")}</div>
  <div class="note">Road colour shows speed against free flow: grey is moving, amber is slow, red is stopped. Drag to ${st.mixTo > .5 ? "rotate" : "pan"}, scroll to zoom.</div>`;
  $$("#tab0 .plan").forEach(b => b.onclick = () => setPlan(b.dataset.plan));
}
function renderCompare() {
  const rows = order.map(k => ({ k, m: plans[k].metrics })), maxv = Math.max(...rows.map(r => r.m.clear90_min));
  const bestK = planBest;
  $("#tab1").innerHTML = `<h2>What each plan buys you</h2><p>Time until 90% of the crowd is home, counted in people (a bus carries many). Shorter is better.</p>
  <div style="margin:14px 0 4px">${rows.map(r => `<div class="hb"><span class="n">${plans[r.k].short}</span><span class="tr"><span class="f" style="width:${r.m.clear90_min / maxv * 100}%;background:${PCOL[r.k]}"></span></span><b>${r.m.clear90_min.toFixed(0)} min</b></div>`).join("")}</div>
  <h3>Cars waiting to leave</h3><canvas class="chart" id="cQueue"></canvas><div class="keys" id="qKeys" style="margin-top:8px"></div>
  <h3>All the numbers</h3><table class="tbl"><tr><th></th><th>90% home</th><th>Extra delay</th><th>Worst wait</th><th>Speed near</th></tr>
  ${rows.map(r => { const b = r.k === bestK; return `<tr class="${r.k === planKey ? "sel" : ""}"><td>${plans[r.k].short}</td><td class="${b ? "win" : ""}">${r.m.clear90_min.toFixed(0)} min</td><td>${r.m.mean_extra_min.toFixed(1)} min</td><td>${r.m.p90_wait_min.toFixed(0)} min</td><td>${r.m.near_speed_kmh.toFixed(0)} km/h</td></tr>`; }).join("")}</table>
  <div class="note">Extra delay is the mean extra time a departing car needs over an empty-road trip. Worst wait is the 90th percentile time a car sits in its car park before it can move.</div>`;
  $("#qKeys").innerHTML = order.map(k => `<span><i style="background:${PCOL[k]}"></i>${plans[k].short}</span>`).join("");
  drawQueue();
}
function takeaway(sc, keys) {
  const wins = {}; sc.forEach(s => { const b = keys.reduce((a, k) => (s.results[k] != null && (a == null || s.results[k] < s.results[a])) ? k : a, null); if (b) wins[b] = (wins[b] || 0) + 1; });
  const top = Object.keys(wins).sort((a, b) => wins[b] - wins[a]), lead = top[0];
  const worse = keys.filter(k => k !== "baseline" && sc.some(s => s.results.baseline != null && s.results[k] != null && s.results[k] > s.results.baseline + 1));
  let t = `<b>${plans[lead].title}</b> is fastest in ${wins[lead]} of ${sc.length} scenarios` + (top[1] ? `, <b>${plans[top[1]].title}</b> in ${wins[top[1]]}` : "") + ".";
  if (worse.length) t += ` ${worse.map(k => plans[k].short).join(", ")} ${worse.length > 1 ? "do" : "does"} worse than doing nothing in at least one scenario, so the ranking is not automatic.`;
  return t;
}
function renderStress() {
  const sc = P.stress && P.stress.scenarios || [];
  if (!sc.length) { $("#tab2").innerHTML = `<h2>Stress test</h2><p>No stress scenarios were run for this study.</p>`; return; }
  const keys = order;
  $("#tab2").innerHTML = `<h2>Does the answer survive a bad night?</h2><p>The same plans re-run when the evening goes differently. A good plan keeps its lead.</p>
  <table class="tbl st"><tr><th></th>${keys.map(k => `<th>${plans[k].short.replace("Shuttle push", "Shuttle").replace("Relief road", "Relief").replace("Contraflow", "Contra").replace("Baseline", "Base")}</th>`).join("")}</tr>${sc.map(s => { const best = keys.reduce((a, k) => (s.results[k] != null && (a == null || s.results[k] < s.results[a])) ? k : a, null); return `<tr><td>${s.name}</td>${keys.map(k => `<td class="${k === best ? "win" : ""}">${s.results[k] != null ? s.results[k].toFixed(0) : "—"}</td>`).join("")}</tr>`; }).join("")}</table>
  <p style="margin-top:14px">${takeaway(sc, keys)}</p>
  <div class="note">Minutes until 90% of the crowd is home, re-run on a longer clock so slow plans finish. Highlighted: the fastest plan in each scenario.</div>
  ${sc.map(s => `<h3>${s.name}</h3><p>${s.desc}</p>`).join("")}`;
}
function renderMethod() {
  $("#tab3").innerHTML = `<h2>How this was made</h2>
  <p><b>The city.</b> ${P.place_note}. Roads, buildings and land cover come from that source; the stadium, its gates and car parks are described in the study.</p>
  <p><b>The crowd.</b> ${fmt(S.attendance)} people (of ${fmt(S.capacity)} seats). Each person picks a way home, then takes a lognormal few minutes to reach their gate or car. Fans walk from their gate to the car park they prefer. These are modelled, not observed.</p>
  <p><b>The traffic.</b> Every car is simulated one by one with an intelligent-driver car-following model on the street network, with ${Math.round(P.params.bg_fraction * 100)}% of the ordinary evening traffic mixed in. Routes come from a user-equilibrium assignment that already knows about the crowd.</p>
  <p><b>What the page shows.</b> Positions are recorded every ${KDT} s and interpolated. Road colour is the mean speed on each street against its free-flow speed in 30 s windows. Walkers are drawn as one dot per roughly three people.</p>
  <div class="note">Treat the minutes as a comparison between plans, not a forecast. Change the demand, the layout or the road capacity and the absolute numbers move; the ranking is what the stress tab checks.</div>
  <p style="color:var(--faint);font:11px var(--mono)">${P.place_note.indexOf("OpenStreetMap") >= 0 ? "Map data © OpenStreetMap contributors (ODbL)." : "Demo district: invented, for development and offline use."}</p>`;
}

// ------------------------------------------------------------------ charts
function setupCanvas(c, h) { const r = c.getBoundingClientRect(), d = Math.min(window.devicePixelRatio || 1, 2); c.width = Math.max(10, r.width * d); c.height = (h || r.height) * d; const g = c.getContext("2d"); g.setTransform(d, 0, 0, d, 0, 0); return [g, r.width, h || r.height]; }
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
function drawQueue() {
  const c = $("#cQueue"); if (!c || !c.offsetParent) return; const [g, w, h] = setupCanvas(c, 190);
  const pad = { l: 38, r: 8, t: 10, b: 22 }, maxq = Math.max(...order.map(k => Math.max(...plans[k].series.queue))) * 1.05, X0 = t => pad.l + t / TMAX * (w - pad.l - pad.r), Y0 = v => h - pad.b - v / maxq * (h - pad.t - pad.b);
  g.strokeStyle = css("--line"); g.fillStyle = css("--faint"); g.font = "10px " + css("--mono"); g.lineWidth = 1;
  for (let i = 0; i <= 4; i++) { const v = maxq * i / 4, y = Y0(v); g.beginPath(); g.moveTo(pad.l, y); g.lineTo(w - pad.r, y); g.stroke(); g.textAlign = "right"; g.fillText(fmt(v), pad.l - 5, y + 3); }
  g.textAlign = "center"; for (let m = 0; m <= TMAX / 60; m += 15) g.fillText(m + "′", X0(m * 60), h - 6);
  for (const k of order) { const s = plans[k].series; g.strokeStyle = PCOL[k]; g.lineWidth = k === planKey ? 2.6 : 1.4; g.globalAlpha = k === planKey ? 1 : .7; g.beginPath(); s.t.forEach((t, i) => { if (t > TMAX) return; const x = X0(t), y = Y0(s.queue[i]); i ? g.lineTo(x, y) : g.moveTo(x, y); }); g.stroke(); }
  g.globalAlpha = 1; g.strokeStyle = css("--ink"); g.lineWidth = 1; g.beginPath(); g.moveTo(X0(st.T), pad.t); g.lineTo(X0(st.T), h - pad.b); g.stroke();
}
const tl = $("#tl");
function drawTimeline() {
  const [g, w, h] = setupCanvas(tl), pad = 2, X0 = t => pad + t / TMAX * (w - 2 * pad), Y0 = v => h - 4 - v * (h - 10);
  g.clearRect(0, 0, w, h);
  g.strokeStyle = css("--line2"); g.fillStyle = css("--faint"); g.font = "10px " + css("--mono"); g.lineWidth = 1; g.textAlign = "center";
  for (let m = 0; m <= TMAX / 60; m += 10) { const x = X0(m * 60); g.beginPath(); g.moveTo(x, h - 14); g.lineTo(x, h - 9); g.stroke(); if (m % 20 === 0) g.fillText("+" + m, x, 10); }
  for (const k of order) { if (k === planKey) continue; const s = plans[k].series; g.strokeStyle = css("--line2"); g.lineWidth = 1; g.beginPath(); s.t.forEach((t, i) => { if (t > TMAX) return; const x = X0(t), y = Y0(s.cleared[i]); i ? g.lineTo(x, y) : g.moveTo(x, y); }); g.stroke(); }
  const s = plans[planKey].series, acc = css("--acc"); g.beginPath(); s.t.forEach((t, i) => { if (t > TMAX) return; const x = X0(t), y = Y0(s.cleared[i]); i ? g.lineTo(x, y) : g.moveTo(x, y); }); g.strokeStyle = acc; g.lineWidth = 2.2; g.stroke();
  g.lineTo(X0(TMAX), h - 4); g.lineTo(X0(0), h - 4); g.closePath(); g.globalAlpha = .13; g.fillStyle = acc; g.fill(); g.globalAlpha = 1;
  const m90 = plans[planKey].metrics.clear90_min * 60; if (m90 < TMAX) { g.fillStyle = acc; g.beginPath(); g.arc(X0(m90), Y0(.9), 3.6, 0, 7); g.fill(); }
  const x = X0(st.T); g.strokeStyle = css("--ink"); g.lineWidth = 1.5; g.beginPath(); g.moveTo(x, 0); g.lineTo(x, h); g.stroke(); g.fillStyle = css("--ink"); g.beginPath(); g.arc(x, Y0(sample(s.cleared, st.T)), 4, 0, 7); g.fill();
}
function sample(arr, T, ser) { const t = ser || plans[planKey].series.t, i = clamp(T / 30, 0, arr.length - 1), a = Math.floor(i), b = Math.min(a + 1, arr.length - 1), f = i - a, va = arr[a] == null ? arr[b] : arr[a], vb = arr[b] == null ? va : arr[b]; return va == null ? 0 : lerp(va, vb, f); }

// ------------------------------------------------------------------ labels
const labels = [];
function addLabel(text, x, y, h, cls, extra) { const el = document.createElement("div"); el.className = "lab " + (cls || ""); el.innerHTML = text + (extra ? `<b>${extra}</b>` : ""); $("#labels").appendChild(el); labels.push({ el, p: new THREE.Vector3(x, h, -y), cls }); }
addLabel(S.name, 0, 0, 62, "", fmt(S.capacity));
S.gates.forEach(g => addLabel(g.name, g.x, g.y, 6, "sm"));
S.lots.forEach(l => { const cx = l.poly.reduce((a, p) => a + p[0], 0) / l.poly.length, cy = l.poly.reduce((a, p) => a + p[1], 0) / l.poly.length; addLabel(l.name, cx, cy, 8, "sm", fmt(l.capacity)); });
S.transit.forEach(t => addLabel(t.name, t.x, t.y, 10, "sm"));
const tmpv = new THREE.Vector3();
function placeLabels() {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  for (const L of labels) {
    tmpv.copy(L.p); tmpv.y *= (L.cls === "sm" ? 1 : U.uH.value); tmpv.project(camera);
    const x = (tmpv.x * .5 + .5) * w, y = (-tmpv.y * .5 + .5) * h, ok = tmpv.z < 1 && x > -40 && x < w + 40 && y > 40 && y < h - 20;
    L.el.style.opacity = ok ? (L.cls === "sm" ? (st.span < 2600 ? 1 : 0) : 1) : 0; L.el.style.transform = `translate(${x}px,${y}px) translate(-50%,-100%)`; L.el.style.left = 0; L.el.style.top = 0;
  }
}

// ------------------------------------------------------------------ theme
function applyTheme(t) {
  const D = PAL.day, N = PAL.night, L = k => mixc(D[k], N[k], t);
  const bg = L("bg"); scene.background = new THREE.Color(...bg); U.uFog.value.setRGB(...bg); scene.fog.color.setRGB(...bg);
  groundMat.color.setRGB(...L("ground")); for (const k in areaMats) areaMats[k].color.setRGB(...L(k)); lotMat.color.setRGB(...L("lot"));
  v3(U.uRoadA, L("roadMinor")); v3(U.uRoadB, L("roadMajor")); v3(U.uCase, L("casing")); v3(U.uSun, mixc(D.sun, N.sun, t)); v3(U.uSunCol, mixc(D.sunCol, N.sunCol, t)); v3(U.uAmb, mixc(D.amb, N.amb, t));
  for (let i = 0; i < 10; i++) v3({ value: U.uUse.value[i] }, mixc(D.use[i], N.use[i], t));
  U.uNight.value = t; glowMat.opacity = t * .95; beamMat.opacity = t * .04; lampMat.opacity = t;
  const nm = t > .5; if (document.documentElement.dataset.theme !== (nm ? "night" : "day")) document.documentElement.dataset.theme = nm ? "night" : "day";
}

// ------------------------------------------------------------------ vehicle update
const dummy = new THREE.Object3D(), tmpC = new THREE.Color();
const CH = { ev: hex("#ee8458"), evD: hex("#1f4f96"), bus: hex("#6aa6ee"), busD: hex("#3a67a8") };
const BG = { d: [hex("#8a93a1"), hex("#a39c8c"), hex("#7d8aa0"), hex("#9aa3ad")], n: [hex("#8c97ad"), hex("#a8a089"), hex("#7f8ca8"), hex("#b3bac8")] };
const PARK = { d: [hex("#9a9588"), hex("#a79f8e"), hex("#8f98a6")], n: [hex("#313a4b"), hex("#3a3f4c"), hex("#2f3a52")] };
let parkState = null;
function frameVehicles() {
  const pr = cur; if (!pr) return;
  const pk = pr.pk, T = st.T, fk = (T + WARM) / KDT, N = pr.N, t = st.night, szK = clamp(st.span / 900, 1, 4.2) * (1 + .9 * (1 - U.uH.value)), nightIdx = t > .5;
  let nc = 0, nb = 0, nl = 0;
  const geo = pr.geo;
  for (let n = 0; n < N; n++) {
    const nf = pk.nf[n]; if (!nf) continue;
    const local = fk - pk.f0[n]; if (local < 0 || local > nf - 1) continue;
    const i0 = Math.min(Math.floor(local), nf - 2 < 0 ? 0 : nf - 2), a = nf > 1 ? local - i0 : 0, j = pk.t_off[n] + i0;
    const s = nf > 1 ? lerp(pr.S[j], pr.S[j + 1], a) : pr.S[j], ln = nf > 1 ? lerp(pk.dlane[j], pk.dlane[j + 1], a) : pk.dlane[j];
    const ri = pk.v_route[n], cum = pr.rc(ri), r0 = pk.r_off[ri], nE = cum.length - 1;
    let lo = 0, hi = nE - 1; if (s >= cum[nE]) lo = nE - 1; else while (lo < hi) { const m = (lo + hi + 1) >> 1; if (cum[m] <= s) lo = m; else hi = m - 1; }
    const e = pk.r_edges[r0 + lo], sg = pk.eseg[e]; if (sg === 65535 || !geo[sg]) continue;
    const sd = segData(sg), el = pk.elen[e] || 1, off = clamp(s - cum[lo], 0, el), rev = pk.erev[e] === 1;
    let u = off / el * sd.L; if (rev) u = sd.L - u;
    const cumS = sd.cum; let q = 1; while (q < cumS.length - 1 && cumS[q] < u) q++;
    const pa = sd.pts[q - 1], pb = sd.pts[q], seg = (cumS[q] - cumS[q - 1]) || 1, f = clamp((u - cumS[q - 1]) / seg, 0, 1);
    let dx = (pb[0] - pa[0]) / seg, dy = (pb[1] - pa[1]) / seg;
    const gd = geo[sg], lanes = rev ? gd.B : gd.F, li = Math.min(ln, Math.max(lanes - 1, 0));
    let lat = gd.two ? (li + .5) * 3.5 : (li + .5 - lanes / 2) * 3.5; if (rev) lat = -lat;
    const x = lerp(pa[0], pb[0], f) + dy * lat, y = lerp(pa[1], pb[1], f) - dx * lat;
    if (rev) { dx = -dx; dy = -dy; }
    const kind = pk.v_kind[n], ev = pk.v_tag[n] > 0;
    const bus = kind === 2;
    dummy.position.set(x, 0.15, -y); dummy.rotation.set(0, Math.atan2(dx, dy) + Math.PI, 0);
    if (bus) { dummy.scale.set(2.6 * szK ** .6, 3.2 * U.uH.value + .6 * (1 - U.uH.value), 11.5 * szK ** .8); dummy.updateMatrix(); busMesh.setMatrixAt(nb, dummy.matrix); tmpC.setRGB(...(t > .5 ? CH.bus : CH.busD)); busMesh.setColorAt(nb++, tmpC); }
    else { dummy.scale.set(2.2 * szK ** .6, 1.7 * U.uH.value + .5 * (1 - U.uH.value), 5.4 * szK ** .8); dummy.updateMatrix(); carMesh.setMatrixAt(nc, dummy.matrix); const c = ev ? (t > .5 ? CH.ev : CH.evD) : (BG[t > .5 ? "n" : "d"][n & 3]); tmpC.setRGB(c[0], c[1], c[2]); carMesh.setColorAt(nc++, tmpC); }
    if (t > .02 && nl < MAXV - 1) {
      const fw = 2.2 * szK ** .6, hx = x + dx * fw, hy = y + dy * fw, bx = x - dx * fw, by = y - dy * fw;
      lampPos[nl * 3] = hx; lampPos[nl * 3 + 1] = 1.0; lampPos[nl * 3 + 2] = -hy; lampCol[nl * 3] = 1; lampCol[nl * 3 + 1] = .92; lampCol[nl * 3 + 2] = .72; nl++;
      lampPos[nl * 3] = bx; lampPos[nl * 3 + 1] = 1.0; lampPos[nl * 3 + 2] = -by; lampCol[nl * 3] = .9; lampCol[nl * 3 + 1] = .18; lampCol[nl * 3 + 2] = .12; nl++;
    }
    if (nc >= MAXV - 1) break;
  }
  carMesh.count = nc; carMesh.instanceMatrix.needsUpdate = true; if (carMesh.instanceColor) carMesh.instanceColor.needsUpdate = true;
  busMesh.count = nb; busMesh.instanceMatrix.needsUpdate = true; if (busMesh.instanceColor) busMesh.instanceColor.needsUpdate = true;
  lampGeo.setDrawRange(0, nl); lampGeo.attributes.position.needsUpdate = true; lampGeo.attributes.color.needsUpdate = true;
  // parked cars
  let np = 0;
  for (let n = 0; n < N; n++) {
    if (isNaN(pr.slots[n * 3])) continue;
    const gone = T >= pk.v_in[n] - 2; if (gone) continue;
    dummy.position.set(pr.slots[n * 3], 0.1, -pr.slots[n * 3 + 1]); dummy.rotation.set(0, 0, 0);
    dummy.scale.set(1.8 * szK ** .5, (1.4 * U.uH.value + .4 * (1 - U.uH.value)), 4.1 * szK ** .6); dummy.updateMatrix(); parkMesh.setMatrixAt(np, dummy.matrix);
    const c = PARK[t > .5 ? "n" : "d"][n % 3]; tmpC.setRGB(c[0], c[1], c[2]); parkMesh.setColorAt(np++, tmpC);
  }
  parkMesh.count = np; parkMesh.instanceMatrix.needsUpdate = true; if (parkMesh.instanceColor) parkMesh.instanceColor.needsUpdate = true;
  // walkers
  const wk = pr.wk, A = pr.wends; let nw = 0; const dayWalk = t > .5 ? [.95, .9, .78] : [.35, .33, .3];
  for (let i = 0; i < wk.p_ts.length && nw < WMAX; i++) {
    const t0 = wk.p_ts[i], t1 = wk.p_te[i]; if (T < t0 || T > t1) continue;
    const uu = (T - t0) / Math.max(t1 - t0, 1), x = lerp(A[i * 4], A[i * 4 + 2], uu) + Math.sin(T * .8 + i) * 1.3, y = lerp(A[i * 4 + 1], A[i * 4 + 3], uu) + Math.cos(T * .7 + i) * 1.3;
    walkPos[nw * 3] = x; walkPos[nw * 3 + 1] = 1.2; walkPos[nw * 3 + 2] = -y;
    const k = wk.p_kind[i], c = k === 0 ? [.95, .75, .3] : k === 1 ? [.4, .8, .75] : [.95, .55, .35];
    walkCol[nw * 3] = c[0]; walkCol[nw * 3 + 1] = c[1]; walkCol[nw * 3 + 2] = c[2]; nw++;
  }
  walkGeo.setDrawRange(0, nw); walkGeo.attributes.position.needsUpdate = true; walkGeo.attributes.color.needsUpdate = true;
  walkMat.size = clamp(st.span / 380, 4, 14) * (1 + .6 * (1 - U.uH.value));
}
function frameRoads() {
  const pr = cur; if (!pr || !pr.road) return;
  const pk = pr.pk, E = pk.eseg.length, w = (st.T + WARM) / WIN - .5, w0 = clamp(Math.floor(w), 0, pr.nWin - 1), w1 = clamp(w0 + 1, 0, pr.nWin - 1), f = clamp(w - w0, 0, 1);
  const val = (k) => { if (k < 0) return -1; const a = pk.esr[w0 * E + k], b = pk.esr[w1 * E + k]; const va = a === 255 ? 250 : a, vb = b === 255 ? 250 : b; return lerp(va, vb, f); };
  for (const s of pr.road.used) {
    const g = pr.road.geo[s], fr = val(pr.road.fe[s]), br = val(pr.road.be[s]); let r = fr, l = br;
    if (!g.two) { r = l = fr >= 0 ? fr : br; }
    ratioArr[s * 4] = clamp(r, 0, 255) | 0; ratioArr[s * 4 + 1] = clamp(l, 0, 255) | 0;
  }
  ratioTex.needsUpdate = true;
}
// scale: shader compares ratio r (0..1); texture stores ratio*250 in 0..255 -> normalised value is /255, so rescale inside via fixed factor
roadMat.fragmentShader = roadMat.fragmentShader.replace("float r=side>0.0?t.r:t.g;", "float r=(side>0.0?t.r:t.g)*(255.0/250.0);");
roadMat.needsUpdate = true;

// ------------------------------------------------------------------ camera
function updateCamera() {
  const m = ease(st.mix), fov = lerp(24, 36, m); camera.fov = fov; camera.aspect = canvas.clientWidth / canvas.clientHeight;
  const span = st.span, dist = span / (2 * Math.tan(fov * Math.PI / 360)), pitch = lerp(1.553, st.userPitch, m), yaw = lerp(0, st.userYaw, m);
  camera.position.set(st.tx + dist * Math.cos(pitch) * Math.sin(yaw), dist * Math.sin(pitch), -st.tz + dist * Math.cos(pitch) * Math.cos(yaw));
  camera.near = Math.max(10, dist * .05); camera.far = dist * 8 + 4000; camera.up.set(0, 1, 0); camera.lookAt(st.tx, 0, -st.tz); camera.updateProjectionMatrix();
  U.uH.value = ease(clamp(st.mix * 1.05 - .02, 0, 1)); U.uFogDen.value = lerp(.00003, .00026 * (2000 / Math.max(span, 900)) ** .5, m); scene.fog.density = U.uFogDen.value;
}
function fit() { const w = innerWidth, h = innerHeight; renderer.setSize(w, h, false); }
addEventListener("resize", () => { fit(); drawTimeline(); drawQueue(); });
let drag = null;
canvas.addEventListener("pointerdown", e => { canvas.setPointerCapture(e.pointerId); drag = { x: e.clientX, y: e.clientY, pan: e.button === 2 || e.shiftKey || st.mix < .5 }; canvas.classList.add("drag"); st.idle = false; $(".hint").style.opacity = 0; });
canvas.addEventListener("pointermove", e => {
  if (!drag) return; const dx = e.clientX - drag.x, dy = e.clientY - drag.y; drag.x = e.clientX; drag.y = e.clientY;
  if (drag.pan) { const k = st.span / canvas.clientHeight, m = ease(st.mix), yaw = lerp(0, st.userYaw, m), c = Math.cos(yaw), sn = Math.sin(yaw), pk = 1 / Math.max(Math.sin(lerp(1.553, st.userPitch, m)), .35); st.tx += -dx * k * c - dy * k * pk * sn; st.tz += -dx * k * sn + dy * k * pk * c; }
  else { st.userYaw -= dx * .006; st.userPitch = clamp(st.userPitch + dy * .005, .22, 1.35); }
});
const endDrag = () => { drag = null; canvas.classList.remove("drag"); };
canvas.addEventListener("pointerup", endDrag); canvas.addEventListener("pointercancel", endDrag); canvas.addEventListener("contextmenu", e => e.preventDefault());
canvas.addEventListener("wheel", e => { e.preventDefault(); st.span = clamp(st.span * Math.exp(e.deltaY * .0011), 220, 4600); st.idle = false; }, { passive: false });
let pinch = null;
canvas.addEventListener("touchmove", e => { if (e.touches.length === 2) { const d = Math.hypot(e.touches[0].clientX - e.touches[1].clientX, e.touches[0].clientY - e.touches[1].clientY); if (pinch) st.span = clamp(st.span * pinch / d, 220, 4600); pinch = d; e.preventDefault(); } }, { passive: false });
canvas.addEventListener("touchend", () => pinch = null);

// ------------------------------------------------------------------ controls
function setMode(m3) { st.mixTo = m3 ? 1 : 0; $$("[data-mode]").forEach(b => b.classList.toggle("on", (b.dataset.mode === "3d") === !!m3)); store.set("sn_mode", m3 ? "3d" : "2d"); if (m3) { st.span = Math.min(st.span, 2300); } }
function setNight(n) { st.nightTo = n ? 1 : 0; $$("[data-theme-btn]").forEach(b => b.classList.toggle("on", (b.dataset.themeBtn === "night") === !!n)); store.set("sn_theme", n ? "night" : "day"); }
$$("[data-mode]").forEach(b => b.onclick = () => setMode(b.dataset.mode === "3d"));
$$("[data-theme-btn]").forEach(b => b.onclick = () => setNight(b.dataset.themeBtn === "night"));
$$("[data-speed]").forEach(b => b.onclick = () => { st.speed = +b.dataset.speed; $$("[data-speed]").forEach(x => x.classList.toggle("on", x === b)); });
$$(".tabs button").forEach((b, i) => b.onclick = () => showTab(i));
function showTab(i) { st.tab = i; $$(".tabs button").forEach((b, j) => b.classList.toggle("on", i === j)); $$(".tab").forEach((t, j) => t.classList.toggle("on", i === j)); if (i === 1) drawQueue(); }
$("#panelBtn").onclick = () => { st.panel = !st.panel; $(".panel").classList.toggle("hide", !st.panel); $("#panelBtn").textContent = st.panel ? "Hide panel" : "Show panel"; };
$("#play").onclick = () => togglePlay();
function togglePlay(v) { st.playing = v == null ? !st.playing : v; if (st.playing && st.T >= TMAX - 1) st.T = 0; $("#play").innerHTML = st.playing ? '<svg viewBox="0 0 16 16"><rect x="3" y="2" width="3.4" height="12" fill="currentColor"/><rect x="9.6" y="2" width="3.4" height="12" fill="currentColor"/></svg>' : '<svg viewBox="0 0 16 16"><path d="M3.5 1.8v12.4L14 8z" fill="currentColor"/></svg>'; }
function scrubTo(e) { const r = tl.getBoundingClientRect(); st.T = clamp((e.clientX - r.left - 2) / (r.width - 4), 0, 1) * TMAX; }
let scrubbing = false; tl.addEventListener("pointerdown", e => { scrubbing = true; tl.setPointerCapture(e.pointerId); scrubTo(e); }); tl.addEventListener("pointermove", e => { if (scrubbing) scrubTo(e); }); tl.addEventListener("pointerup", () => scrubbing = false);
addEventListener("keydown", e => { if (e.target.tagName === "INPUT") return; if (e.code === "Space") { e.preventDefault(); togglePlay(); } else if (e.key === "2") setMode(false); else if (e.key === "3") setMode(true); else if (e.key === "n") setNight(st.nightTo < .5); else if (e.key === "ArrowRight") st.T = clamp(st.T + 60, 0, TMAX); else if (e.key === "ArrowLeft") st.T = clamp(st.T - 60, 0, TMAX); else if (/^[4-9]$/.test(e.key) && order[+e.key - 4]) setPlan(order[+e.key - 4]); });
$("#focus").onclick = () => { st.tx = 60; st.tz = 40; st.span = st.mixTo > .5 ? 1250 : 1700; st.userYaw = -.55; st.userPitch = .86; };

async function setPlan(key) {
  if (planKey === key && cur) return; $("#busy").style.opacity = 1;
  const pr = await loadPlan(key); planKey = key; cur = pr;
  pr.road = buildRoads(pr.pk); pr.geo = pr.road.geo; if (!pr.wends) pr.wends = walkEnds(pr.wk);
  $("#planName").textContent = plans[key].title; renderPlans(); if (st.tab === 1) renderCompare(); showTabKeep(); $("#busy").style.opacity = 0;
  drawTimeline();
}
function showTabKeep() { $$(".tab").forEach((t, j) => t.classList.toggle("on", st.tab === j)); }

// ------------------------------------------------------------------ KPIs and clock
function updateKpis() {
  const s = plans[planKey].series, b = plans.baseline && plans.baseline.series, T = st.T;
  const q = sample(s.queue, T), r = sample(s.road, T), c = sample(s.cleared, T) * 100, sp = s.near_speed ? sample(s.near_speed.map(v => v == null ? null : v), T) : 0;
  const bq = b ? sample(b.queue, T) : q, bc = b ? sample(b.cleared, T) * 100 : c;
  $("#k1").innerHTML = `${fmt(q)}`; $("#k2").innerHTML = `${fmt(r)}`; $("#k3").innerHTML = `${c.toFixed(0)}<small>%</small>`; $("#k4").innerHTML = `${sp.toFixed(0)}<small>km/h</small>`;
  const g1 = $("#g1"), g3 = $("#g3");
  if (planKey === "baseline") { g1.textContent = "reference plan"; g1.className = "g"; g3.textContent = "reference plan"; g3.className = "g"; }
  else { const dq = q - bq, dc = c - bc; g1.textContent = (dq <= 0 ? "▼ " : "▲ ") + fmt(Math.abs(dq)) + " vs baseline"; g1.className = "g " + (dq <= 0 ? "up" : "dn"); g3.textContent = (dc >= 0 ? "▲ " : "▼ ") + Math.abs(dc).toFixed(0) + " pts vs baseline"; g3.className = "g " + (dc >= 0 ? "up" : "dn"); }
  const mins = WHISTLE + T / 60, hh = Math.floor(mins / 60) % 24, mm = Math.floor(mins % 60), after = Math.floor(T / 60), ss = Math.floor(T % 60);
  $("#clock").innerHTML = `${String(hh).padStart(2, "0")}:${String(mm).padStart(2, "0")}<small>+${after}:${String(ss).padStart(2, "0")} after whistle</small>`;
  U.uFill.value = clamp(1 - c / 100 * 1.15, .08, 1);
}

// ------------------------------------------------------------------ main loop
fit(); applyTheme(st.night); renderCompare(); renderStress(); renderMethod();
await setPlan("baseline");
setMode(st.mixTo > .5); setNight(st.nightTo > .5);
$("#planName").textContent = plans[planKey].title;
showTab(0);
let last = performance.now(), frame = 0;
function loop(now) {
  if (st.manual) { last = now; requestAnimationFrame(loop); return; }
  const dt = Math.min((now - last) / 1000, .1); last = now; frame++;
  if (st.playing) { st.T += dt * st.speed; if (st.T >= TMAX) { st.T = TMAX; togglePlay(false); } }
  if (Math.abs(st.mix - st.mixTo) > .001) st.mix += Math.sign(st.mixTo - st.mix) * Math.min(Math.abs(st.mixTo - st.mix), dt / 1.1); else st.mix = st.mixTo;
  if (Math.abs(st.night - st.nightTo) > .001) { st.night += Math.sign(st.nightTo - st.night) * Math.min(Math.abs(st.nightTo - st.night), dt / .9); applyTheme(st.night); } else if (st.night !== st.nightTo) { st.night = st.nightTo; applyTheme(st.night); }
  if (st.idle && st.mixTo > .5) st.userYaw += dt * .035;
  updateCamera(); frameRoads(); frameVehicles(); updateKpis(); placeLabels();
  if (frame % 2 === 0) { drawTimeline(); if (st.tab === 1) drawQueue(); }
  renderer.render(scene, camera); requestAnimationFrame(loop);
}
$("#loading").classList.add("done"); setTimeout(() => $("#loading").remove(), 800);
window.__sn = { draw() { st.night = st.nightTo; applyTheme(st.night); updateCamera(); frameRoads(); frameVehicles(); updateKpis(); placeLabels(); renderer.render(scene, camera); }, st, setPlan, setMode, setNight, togglePlay, P, renderer, camera, scene };
requestAnimationFrame(loop);
})().catch(e => { console.error(e); const l = document.getElementById("loading"); if (l) l.innerHTML = "<div><b>Could not start</b>" + String(e && e.message || e) + "</div>"; });
