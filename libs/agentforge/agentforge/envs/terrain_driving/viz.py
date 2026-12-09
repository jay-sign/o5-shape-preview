"""Plots: top-down map, 3D terrain view, animated GIF."""
from __future__ import annotations

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import cm
from matplotlib.colors import LightSource
from matplotlib.patches import Circle

from . import sim
from .scenario import DriveResult, Scenario

L, G = sim.L, sim.G


def _title(res):
    if res is None:
        return ""
    return f"{'REACHED' if res.success else res.reason.upper()}  {res.seconds:.1f}s"


def plot_topdown(ax, scn: Scenario, res=None):
    ls = LightSource(azdeg=315, altdeg=40)
    rgb = ls.shade(scn.height, cmap=cm.terrain, vert_exag=2.0, blend_mode="soft")
    ax.imshow(rgb, origin="lower", extent=(0, L, 0, L))
    gy, gx = np.gradient(scn.height)
    steep = np.hypot(gx, gy) > sim.HAZARD
    ov = np.zeros((G, G, 4)); ov[steep] = [0.9, 0.1, 0.1, 0.55]
    ax.imshow(ov, origin="lower", extent=(0, L, 0, L))
    for x, y, r in scn.obstacles:
        ax.add_patch(Circle((x, y), r, color="#222", ec="white", lw=0.8, zorder=3))
    if res is not None:
        ax.plot(res.path[:, 0], res.path[:, 1], color="#ff2d95", lw=2, zorder=4)
        ax.plot(*res.path[-1, :2], "x", color="#ff2d95", ms=7, mew=2, zorder=5)
    th = np.deg2rad(scn.heading_deg)
    ax.plot(*scn.start, "o", color="lime", ms=9, mec="k", zorder=6)
    ax.arrow(scn.start[0], scn.start[1], 3 * np.cos(th), 3 * np.sin(th), color="lime", width=0.3,
             head_width=1.2, ec="k", lw=0.5, zorder=6)
    ax.plot(*scn.goal, "*", color="gold", ms=16, mec="k", zorder=6)
    ax.set_xlim(0, L); ax.set_ylim(0, L); ax.set_xticks([]); ax.set_yticks([])
    ax.set_title(_title(res), fontsize=10)


def _cylinder(ax, x, y, r, z0, z1):
    a = np.linspace(0, 2 * np.pi, 20)
    zz = np.array([z0, z1])
    ax.plot_surface(x + r * np.cos(a)[None, :], y + r * np.sin(a)[None, :], zz[:, None] * np.ones_like(a)[None, :],
                    color="#222", shade=True, alpha=0.95, linewidth=0, zorder=3)


def plot_3d(ax, scn: Scenario, res=None):
    X, Y = np.meshgrid(np.arange(G), np.arange(G))
    Z = scn.height
    ls = LightSource(azdeg=315, altdeg=45)
    rgb = ls.shade(Z, cmap=cm.terrain, vert_exag=2.0, blend_mode="soft")
    ax.computed_zorder = False          # draw in explicit zorder so path/obstacles are never hidden by the surface
    ax.plot_surface(X, Y, Z, facecolors=rgb, rstride=1, cstride=1, linewidth=0, antialiased=False, shade=False, zorder=1)
    for x, y, r in scn.obstacles:
        z = float(scn.height_at(np.array([x]), np.array([y]))[0])
        _cylinder(ax, x, y, r, z - 0.5, z + 2.2)
    sz = float(scn.height_at(np.array([scn.start[0]]), np.array([scn.start[1]]))[0])
    gz = float(scn.height_at(np.array([scn.goal[0]]), np.array([scn.goal[1]]))[0])
    ax.plot([scn.goal[0]] * 2, [scn.goal[1]] * 2, [gz, gz + 5], color="gold", lw=3, zorder=8)
    ax.scatter(*scn.goal, gz + 5, marker="*", s=220, color="gold", edgecolor="k", zorder=10)
    ax.scatter(*scn.start, sz + 0.5, s=70, color="lime", edgecolor="k", zorder=10)
    if res is not None:
        p = res.path
        pz = scn.height_at(p[:, 0], p[:, 1]) + 0.4
        ax.plot(p[:, 0], p[:, 1], pz, color="#ff2d95", lw=2.4, zorder=9)
        ax.scatter(p[-1, 0], p[-1, 1], pz[-1] + 0.2, s=90, color="#ff2d95", edgecolor="k", zorder=11)
    zr = max(float(Z.max() - Z.min()), 6.0)
    ax.set_box_aspect((L, L, (zr + 9.5) * 1.1), zoom=1.15)
    ax.set_zlim(Z.min() - 0.5, Z.min() + zr + 9.0)
    ax.view_init(elev=38, azim=-62)
    ax.set_xlim(0, L); ax.set_ylim(0, L)
    ax.set_axis_off()


def animate_3d(scn: Scenario, res: DriveResult, path: str, frames: int = 70, fps: int = 14):
    from matplotlib.animation import FuncAnimation, PillowWriter
    fig = plt.figure(figsize=(7, 5.6))
    ax = fig.add_subplot(111, projection="3d")
    plot_3d(ax, scn, None)
    T = len(res.path)
    idx = np.unique(np.linspace(0, T - 1, min(frames, T)).astype(int))
    pz_all = scn.height_at(res.path[:, 0], res.path[:, 1]) + 0.4
    (trail,) = ax.plot([], [], [], color="#ff2d95", lw=2.4, zorder=9)
    car = ax.scatter([], [], [], s=110, color="#ff2d95", edgecolor="k", zorder=11, depthshade=False)
    txt = fig.text(0.5, 0.93, "", ha="center", fontsize=11)

    def upd(i):
        j = idx[i]
        trail.set_data(res.path[:j + 1, 0], res.path[:j + 1, 1])
        trail.set_3d_properties(pz_all[:j + 1])
        car._offsets3d = ([res.path[j, 0]], [res.path[j, 1]], [pz_all[j] + 0.2])
        txt.set_text(f"t = {j * sim.DT:4.1f}s" + (f"   -  {_title(res)}" if i == len(idx) - 1 else ""))
        return trail, car, txt

    FuncAnimation(fig, upd, frames=len(idx), blit=False).save(path, writer=PillowWriter(fps=fps))
    plt.close(fig)


_HTML_REPLAY = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title>
<style>
:root{--bg:#F4F1EA;--card:#FBF9F5;--ink:#1A1D1B;--mute:#6E736D;--hair:#DFDBD1;--accent:#2563EB;--path:#E11D48;--good:#10B981}
@media(prefers-color-scheme:dark){:root{--bg:#0E1217;--card:#151B23;--ink:#EBF0F5;--mute:#8E99A8;--hair:#27313D;--accent:#60A5FA;--path:#FB7185;--good:#34D399}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.5 system-ui,-apple-system,sans-serif;display:flex;justify-content:center;padding:20px}
.wrap{width:min(760px,100%);background:var(--card);border:1px solid var(--hair);border-radius:16px;padding:20px;display:flex;flex-direction:column;gap:12px}
header{display:flex;justify-content:space-between;align-items:baseline;flex-wrap:wrap;gap:8px}
h1{margin:0;font-size:18px;font-weight:700}.meta{color:var(--mute);font:12px ui-monospace,Menlo,monospace}
.stage{display:flex;justify-content:center}canvas{width:min(520px,100%);aspect-ratio:1;border-radius:10px;border:1px solid var(--hair)}
.bar{display:flex;flex-wrap:wrap;align-items:center;gap:10px;border-top:1px solid var(--hair);padding-top:12px}
button{border:1px solid var(--hair);background:transparent;color:var(--ink);padding:5px 12px;border-radius:8px;cursor:pointer;font:inherit;font-size:13px}
input[type=range]{flex:1;min-width:160px;accent-color:var(--accent)}
</style></head><body><div class="wrap">
<header><h1>__TITLE__</h1><span class="meta" id="stat">Step 0</span></header>
<div class="stage"><canvas id="cv" width="520" height="520"></canvas></div>
<div class="bar"><button id="play">Pause</button><input id="scr" type="range" min="0" value="0"><span class="meta" id="verdict"></span></div>
</div>
<script id="data" type="application/json">__DATA__</script>
<script>
const D=JSON.parse(document.getElementById('data').textContent),cv=document.getElementById('cv'),ctx=cv.getContext('2d');
const scr=document.getElementById('scr'),btn=document.getElementById('play'),stat=document.getElementById('stat'),vd=document.getElementById('verdict');
scr.max=Math.max(0,D.path.length-1);vd.textContent=D.status;let idx=0,play=true,t=null;
const off=document.createElement('canvas');off.width=D.G;off.height=D.G;const oc=off.getContext('2d'),img=oc.createImageData(D.G,D.G);
let hmin=Infinity,hmax=-Infinity;for(const v of D.h){if(v<hmin)hmin=v;if(v>hmax)hmax=v}const span=Math.max(0.5,hmax-hmin);
for(let r=0;r<D.G;r++)for(let c=0;c<D.G;c++){const k=((D.G-1-r)*D.G+c)*4,u=(D.h[r*D.G+c]-hmin)/span,st=D.steep[r*D.G+c];
  img.data[k]=st?210:Math.round(52+130*u);img.data[k+1]=st?55:Math.round(92+110*u);img.data[k+2]=st?55:Math.round(62+65*(1-u));img.data[k+3]=255;}
oc.putImageData(img,0,0);
function draw(){const W=cv.width,S=W/D.L;ctx.clearRect(0,0,W,W);ctx.imageSmoothingEnabled=true;ctx.drawImage(off,0,0,W,W);
  for(const [x,y,r] of D.obs){ctx.fillStyle='#1f242c';ctx.strokeStyle='#fff';ctx.lineWidth=1.5;ctx.beginPath();ctx.arc(x*S,W-y*S,r*S,0,7);ctx.fill();ctx.stroke()}
  ctx.fillStyle='#F59E0B';ctx.beginPath();ctx.arc(D.goal[0]*S,W-D.goal[1]*S,10,0,7);ctx.fill();
  ctx.fillStyle='#10B981';ctx.beginPath();ctx.arc(D.start[0]*S,W-D.start[1]*S,6,0,7);ctx.fill();
  if(idx>0){ctx.strokeStyle='#FB7185';ctx.lineWidth=2.6;ctx.beginPath();for(let i=0;i<=idx;i++){const p=D.path[i],px=p[0]*S,py=W-p[1]*S;i===0?ctx.moveTo(px,py):ctx.lineTo(px,py)}ctx.stroke()}
  const [x,y,th]=D.path[idx]||D.path[0];ctx.save();ctx.translate(x*S,W-y*S);ctx.rotate(-th);
  ctx.fillStyle='#2563EB';ctx.strokeStyle='#fff';ctx.lineWidth=1.5;ctx.beginPath();ctx.rect(-10,-5.5,20,11);ctx.fill();ctx.stroke();
  ctx.fillStyle='#FBBF24';ctx.fillRect(6,-4,4,8);ctx.restore();
  stat.textContent=`t = ${(idx*D.dt).toFixed(1)}s · (${x.toFixed(1)}, ${y.toFixed(1)})m`;scr.value=idx;
}
function tick(){if(!play)return;idx=(idx+1)%D.path.length;draw();t=setTimeout(tick,idx===D.path.length-1?900:65)}
btn.onclick=()=>{play=!play;btn.textContent=play?'Pause':'Play';clearTimeout(t);if(play)tick()};
scr.oninput=()=>{play=false;btn.textContent='Play';clearTimeout(t);idx=+scr.value;draw()};
draw();tick();
</script></body></html>"""


def export_replay_html(scn: Scenario, res: DriveResult, out_path, title: str = "Terrain Driving Replay") -> None:
    """Write a self-contained offline HTML5 canvas replay viewer for ``Scenario`` + ``DriveResult``."""
    import json
    from pathlib import Path

    gy, gx = np.gradient(scn.height)
    steep = (np.hypot(gx, gy) > sim.HAZARD).ravel().astype(int).tolist()
    payload = {
        "L": float(L), "G": int(G), "dt": float(sim.DT),
        "h": np.round(scn.height.ravel(), 3).tolist(),
        "steep": steep,
        "obs": [[round(float(x), 2), round(float(y), 2), round(float(r), 2)] for x, y, r in scn.obstacles],
        "start": [round(float(scn.start[0]), 2), round(float(scn.start[1]), 2)],
        "goal": [round(float(scn.goal[0]), 2), round(float(scn.goal[1]), 2)],
        "path": np.round(res.path, 3).tolist(),
        "status": _title(res),
    }
    raw = json.dumps(payload, separators=(",", ":")).replace("</", "<\\/")
    html = _HTML_REPLAY.replace("__TITLE__", str(title)).replace("__DATA__", raw)
    Path(out_path).write_text(html, encoding="utf-8")
