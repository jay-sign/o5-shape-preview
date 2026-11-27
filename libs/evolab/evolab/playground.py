"""A self-contained HTML replay and a live, local playground. Standard library only."""
from __future__ import annotations

import base64
import json
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional

import numpy as np

from . import theme
from .engine import Sim


# ---------------------------------------------------------------------------------------- shared page
def _shapes(sim, idx) -> dict:
    b = sim.spec.body
    if not getattr(b, "is_morph", False): return {}
    return {int(sim.uid[i]): b.compact(sim.ph[i]) for i in idx}


def _world_json(world) -> dict:
    return dict(W=world.W, H=world.H,
                mats=[dict(id=m.id, name=m.name, color=m.color, floor=m.floor, solid=m.solid, edible=m.edible,
                           door=m.unlocked_by is not None) for m in world.materials],
                species=[dict(id=s.id, name=s.name, color=s.color) for s in world.species_list],
                )


def _body(sim, i) -> list:
    """[size, speed 0..1, sight 0..1] for one agent, or [] when the experiment has no body traits."""
    b = sim.spec.body
    if not len(b): return []
    if getattr(b, "is_morph", False): return [int(sim.uid[i])]
    ph, out = sim.ph[i], [1.0, 0.5, 0.5]
    for j, t in enumerate(b.traits):
        v = float(ph[j])
        if t.kind == "size": out[0] = round(v, 2)
        elif t.kind == "speed": out[1] = round((v - t.low) / (t.high - t.low), 2)
        elif t.kind == "sight": out[2] = round((v - t.low) / (t.high - t.low), 2)
    return out


PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title><style>
:root{--bg:#F3F0E9;--paper:#FBFAF6;--ink:#1A1D1B;--mute:#8C8F89;--hair:#E2DED4;--wall:#2A2F2C;--good:#1E9E78;--shadow:.22;--glow:0}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){--bg:#0E1311;--paper:#121816;--ink:#E8EFEA;--mute:#76847D;--hair:#1E2724;--wall:#2E3935;--good:#5BD39A;--shadow:0;--glow:.55}}
:root[data-theme=dark]{--bg:#0E1311;--paper:#121816;--ink:#E8EFEA;--mute:#76847D;--hair:#1E2724;--wall:#2E3935;--good:#5BD39A;--shadow:0;--glow:.55}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.5 Inter,"Helvetica Neue",ui-sans-serif,system-ui,sans-serif;font-feature-settings:"tnum","cv11";min-height:100vh;display:flex;justify-content:center;transition:background .3s,color .3s}
.wrap{width:min(1120px,100%);padding:28px max(18px,env(safe-area-inset-left)) 36px;display:flex;flex-direction:column;gap:18px}
header{display:flex;align-items:flex-end;justify-content:space-between;gap:16px}
h1{font-size:20px;line-height:1.1;margin:0;font-weight:600;letter-spacing:-.015em}.sub{color:var(--mute);font-size:12.5px;margin-top:6px}
.stage{display:flex;justify-content:center}canvas{max-width:100%;height:auto;display:block;touch-action:none;cursor:crosshair}
.legend{display:flex;gap:28px;flex-wrap:wrap;align-items:center;padding:0 4px}
.sp{display:flex;align-items:center;gap:10px}.sp i{width:9px;height:9px;border-radius:50%}.sp b{font-weight:500}.sp span.n{color:var(--mute);font-variant-numeric:tabular-nums;min-width:2ch}
.sp svg{width:64px;height:16px;overflow:visible;display:block}.meta{margin-left:auto;color:var(--mute);font:12px ui-monospace,SFMono-Regular,Menlo,monospace}
.dock{display:flex;flex-wrap:wrap;gap:8px 22px;align-items:center;padding:12px 4px 0;border-top:1px solid var(--hair)}
.grp{display:flex;align-items:center;gap:4px}.lbl{color:var(--mute);font-size:11px;letter-spacing:.09em;text-transform:uppercase;margin-right:8px}
button,select{white-space:nowrap;font:inherit;font-size:13px;color:var(--mute);background:none;border:0;padding:5px 9px;border-radius:7px;cursor:pointer;transition:color .15s,background .15s}
button:hover,select:hover{color:var(--ink)}button[aria-pressed=true],button.on{color:var(--ink);background:var(--hair)}
select{appearance:none;padding-right:9px}button:focus-visible,select:focus-visible,input:focus-visible{outline:2px solid var(--good);outline-offset:1px}
.play{color:var(--ink);font-weight:600;min-width:62px;text-align:left}
input[type=range]{accent-color:var(--ink);width:160px;height:2px}
kbd{font:11px ui-monospace,Menlo,monospace;color:var(--mute);border:1px solid var(--hair);border-radius:5px;padding:1px 5px;margin-left:4px}
@media (max-width:640px){.meta{margin-left:0}.dock{gap:6px 12px}}@media (prefers-reduced-motion:reduce){*{transition:none!important}}
</style></head><body><div class="wrap">
<header><div><h1>__TITLE__</h1><div class="sub" id="sub"></div></div><div class="grp" id="themeSlot"></div></header>
<div class="stage"><canvas id="cv"></canvas></div>
<div class="legend" id="legend"></div>
<div class="dock" id="dock"></div>
</div><script>
const META=__META__,MODE="__MODE__";const $=id=>document.getElementById(id);
const el=(t,a={},...k)=>{const e=document.createElement(t);for(const x in a){if(x==="on")for(const ev in a.on)e.addEventListener(ev,a.on[ev]);else if(x==="text")e.textContent=a[x];else e.setAttribute(x,a[x])}e.append(...k);return e};
const cv=$("cv"),ctx=cv.getContext("2d"),W=META.W,H=META.H;let CS=24,TK={},floor=new Uint8Array(W*H),obj=new Uint8Array(W*H),agents=[],trails=[],showTrails=false,hover=null;
let SHAPES={};const GEO={},HD={};
function geo(u){if(GEO[u])return GEO[u];const g=SHAPES[u];if(!g)return null;const A=[],P=[];for(let k=0;k<4;k++){A.push(g[1+k]*.5/(k+1));P.push(g[5+k]*6.2832)}
 const rf=th=>{let r=1;for(let k=0;k<4;k++)r+=A[k]*Math.cos((k+1)*th+P[k]);return Math.max(.35,r)},out=[];for(let k=0;k<48;k++){const th=k/48*6.2832,r=rf(th);out.push([r*Math.cos(th),r*Math.sin(th)])}
 const org=[];for(let j=0;j<6;j++){const L=Math.max(0,Math.min(1,(g[9+3*j]-.3)/.7));if(L>.05){const a=g[10+3*j]*6.2832;org.push({k:Math.min(2,Math.floor(g[11+3*j]*3)),a,L,r:rf(a)})}}
 return GEO[u]={sc:.6+.9*g[0],out,org,mouth:g[27],armor:g[28]}}
function drawOrg(u,x,y,rad,hd,color,ph){const G=geo(u);if(!G)return false;const R=rad*G.sc,c=Math.cos(hd),s=Math.sin(hd),T=(a,b)=>[x+R*(a*c-b*s),y+R*(a*s+b*c)],t=performance.now()/180;
 const dk=mixHex(color,TK.ink,.45);ctx.lineCap="round";ctx.lineJoin="round";
 for(const o of G.org){const ca=Math.cos(o.a),sa=Math.sin(o.a),bx=ca*o.r*.92,by=sa*o.r*.92;
  if(o.k===0){const ln=1.9*o.L+.25;ctx.strokeStyle=hexA(color,.8);ctx.lineWidth=Math.max(1,R*.2);ctx.beginPath();for(let k=0;k<=10;k++){const u2=k/10,w=Math.sin(t*3-k*.8+ph)*(.06+.2*o.L)*u2*1.6,p=T(bx+ca*ln*u2-sa*w,by+sa*ln*u2+ca*w);k?ctx.lineTo(p[0],p[1]):ctx.moveTo(p[0],p[1])}ctx.stroke()}
  else if(o.k===1){const ln=.28+.95*o.L,hw=.11+.05*o.L,a1=T(bx-sa*hw,by+ca*hw),a2=T(bx+ca*ln,by+sa*ln),a3=T(bx+sa*hw,by-ca*hw);ctx.fillStyle=dk;ctx.beginPath();ctx.moveTo(...a1);ctx.lineTo(...a2);ctx.lineTo(...a3);ctx.fill()}
  else{const ln=.4+1.5*o.L,bd=.18*Math.sin(t*1.5+ph+o.a);ctx.strokeStyle=hexA(color,.95);ctx.lineWidth=Math.max(1,R*.08);ctx.beginPath();let q;for(let k=0;k<=6;k++){const u2=k/6;q=T(bx+ca*ln*u2-sa*bd*u2*u2,by+sa*ln*u2+ca*bd*u2*u2);k?ctx.lineTo(q[0],q[1]):ctx.moveTo(q[0],q[1])}ctx.stroke();ctx.fillStyle=color;ctx.beginPath();ctx.arc(q[0],q[1],R*.1,0,7);ctx.fill()}}
 ctx.beginPath();G.out.forEach((p,k)=>{const q=T(p[0],p[1]);k?ctx.lineTo(q[0],q[1]):ctx.moveTo(q[0],q[1])});ctx.closePath();ctx.fillStyle=color;ctx.fill();
 ctx.strokeStyle=G.armor>.22?dk:TK.paper;ctx.lineWidth=G.armor>.22?R*(.06+.2*G.armor):CS*.05;ctx.stroke();
 if(G.mouth>.12){const m=G.mouth,f=G.out[0][0];ctx.fillStyle=mixHex(color,TK.ink,.6);ctx.beginPath();[[f*.55,-m*.34],[f,-m*.2],[f,m*.2],[f*.55,m*.34]].forEach((p,k)=>{const q=T(p[0],p[1]);k?ctx.lineTo(q[0],q[1]):ctx.moveTo(q[0],q[1])});ctx.fill()}
 const n0=T(.15,0);ctx.fillStyle=hexA(TK.paper,.9);ctx.beginPath();ctx.arc(n0[0],n0[1],R*.2,0,7);ctx.fill();return true}
const mats={};META.mats.forEach(m=>mats[m.id]=m);const spc={};META.species.forEach(s=>spc[s.id]=s);
const css=n=>getComputedStyle(document.documentElement).getPropertyValue("--"+n).trim();
function tokens(){for(const k of["bg","paper","ink","mute","hair","wall","good","shadow","glow"])TK[k]=css(k)}
const col=m=>m.color||TK.wall;
const mixHex=(a,b,t)=>{const f=h=>{h=h.replace('#','');return[0,2,4].map(i=>parseInt(h.slice(i,i+2),16))},x=f(a),y=f(b);return'#'+x.map((v,i)=>Math.round(v+(y[i]-v)*t).toString(16).padStart(2,'0')).join('')};
const hexA=(h,a)=>{h=h.replace("#","");return"rgba("+parseInt(h.slice(0,2),16)+","+parseInt(h.slice(2,4),16)+","+parseInt(h.slice(4,6),16)+","+a+")"};
function fit(){const w=Math.min(1080,innerWidth-40);CS=Math.max(8,Math.floor(w/W));const d=devicePixelRatio||1;cv.width=W*CS*d;cv.height=H*CS*d;cv.style.width=W*CS+"px";cv.style.height=H*CS+"px";ctx.setTransform(d,0,0,d,0,0);draw()}
const isSolid=i=>{const o=obj[i];return o&&mats[o].solid};
function draw(){tokens();const w=W*CS,h=H*CS;ctx.clearRect(0,0,w,h);ctx.fillStyle=TK.paper;ctx.beginPath();ctx.roundRect(0,0,w,h,CS*.45);ctx.fill();
 const dark=+TK.glow>0;
 // floor zones: tint, hairline edge, quiet label
 const bb={};for(let i=0;i<W*H;i++){const f=floor[i];if(!f)continue;const x=i%W,y=(i/W)|0,m=mats[f];ctx.fillStyle=hexA(col(m),dark?.2:.16);ctx.fillRect(x*CS,y*CS,CS,CS);
  (bb[f]=bb[f]||{x0:1e9,y0:1e9,x1:-1,y1:-1});const b=bb[f];b.x0=Math.min(b.x0,x);b.x1=Math.max(b.x1,x);b.y0=Math.min(b.y0,y);b.y1=Math.max(b.y1,y);
  ctx.strokeStyle=hexA(col(m),.55);ctx.lineWidth=1;ctx.beginPath();
  if(y===0||floor[i-W]!==f){ctx.moveTo(x*CS,y*CS+.5);ctx.lineTo((x+1)*CS,y*CS+.5)}if(y===H-1||floor[i+W]!==f){ctx.moveTo(x*CS,(y+1)*CS-.5);ctx.lineTo((x+1)*CS,(y+1)*CS-.5)}
  if(x===0||floor[i-1]!==f){ctx.moveTo(x*CS+.5,y*CS);ctx.lineTo(x*CS+.5,(y+1)*CS)}if(x===W-1||floor[i+1]!==f){ctx.moveTo((x+1)*CS-.5,y*CS);ctx.lineTo((x+1)*CS-.5,(y+1)*CS)}ctx.stroke()}
 ctx.font="600 "+Math.round(CS*.34)+"px Inter,system-ui,sans-serif";ctx.textAlign="center";ctx.textBaseline="middle";if(ctx.letterSpacing!==undefined)ctx.letterSpacing=Math.round(CS*.05)+"px";
 for(const f in bb){const b=bb[f],m=mats[f];ctx.fillStyle=hexA(col(m),.85);ctx.fillText(m.name.toUpperCase(),(b.x0+b.x1+1)/2*CS,(b.y0+b.y1+1)/2*CS)}if(ctx.letterSpacing!==undefined)ctx.letterSpacing="0px";
 // solids: merged ink, only convex corners rounded
 const r=CS*.28;for(let i=0;i<W*H;i++){const o=obj[i];if(!o)continue;const m=mats[o];if(!m.solid)continue;const x=(i%W)*CS,y=((i/W)|0)*CS,cx=i%W,cy=(i/W)|0;
  if(m.door){ctx.fillStyle=col(m);ctx.beginPath();ctx.roundRect(x+CS*.08,y+CS*.08,CS*.84,CS*.84,CS*.2);ctx.fill();ctx.fillStyle=TK.paper;ctx.beginPath();ctx.roundRect(x+CS*.42,y+CS*.25,CS*.16,CS*.5,CS*.08);ctx.fill();continue}
  const n=cy>0&&obj[i-W]===o,s=cy<H-1&&obj[i+W]===o,we=cx>0&&obj[i-1]===o,ea=cx<W-1&&obj[i+1]===o;ctx.fillStyle=col(m);ctx.beginPath();
  ctx.roundRect(x-(we?.5:0),y-(n?.5:0),CS+(we?.5:0)+(ea?.5:0),CS+(n?.5:0)+(s?.5:0),[(n||we)?0:r,(n||ea)?0:r,(s||ea)?0:r,(s||we)?0:r]);ctx.fill()}
 // objects
 for(let i=0;i<W*H;i++){const o=obj[i];if(!o)continue;const m=mats[o];if(m.solid)continue;const x=((i%W)+.5)*CS,y=(((i/W)|0)+.5)*CS,c=col(m);
  if(m.edible){ctx.fillStyle=hexA(c,.18);ctx.beginPath();ctx.arc(x,y,CS*.3,0,7);ctx.fill();ctx.fillStyle=c;ctx.beginPath();ctx.arc(x,y,CS*.18,0,7);ctx.fill()}
  else{ctx.strokeStyle=c;ctx.lineWidth=CS*.09;ctx.beginPath();ctx.arc(x,y,CS*.26,0,7);ctx.stroke();ctx.fillStyle=c;ctx.beginPath();ctx.arc(x,y,CS*.07,0,7);ctx.fill()}}
 // trails
 if(showTrails&&trails.length>1){const K=trails.length;ctx.lineWidth=CS*.1;ctx.lineCap="round";for(let k=0;k<K-1;k++){const a=trails[k],b=trails[k+1];for(let i=0;i<Math.min(a.length,b.length);i++){if(!b[i][3])continue;ctx.strokeStyle=hexA(spc[b[i][2]].color,.3*(k+1)/K);ctx.beginPath();ctx.moveTo(a[i][0]*CS,a[i][1]*CS);ctx.lineTo(b[i][0]*CS,b[i][1]*CS);ctx.stroke()}}}
 for(const a of agents){if(a[3])continue;ctx.fillStyle=hexA(TK.mute,.55);ctx.beginPath();ctx.arc(a[0]*CS,a[1]*CS,CS*.06,0,7);ctx.fill()}
 for(const a of agents){if(!a[3])continue;const c=spc[a[2]].color,x=a[0]*CS,y=a[1]*CS;
  if(META.morph&&a[6]!==undefined){if(a[4]||a[5])HD[a[6]]=Math.atan2(a[5],a[4]);const hd=HD[a[6]]!==undefined?HD[a[6]]:0,rad=CS*.34;
   if(dark){const g=ctx.createRadialGradient(x,y,rad*.4,x,y,rad*2.1);g.addColorStop(0,hexA(c,.35));g.addColorStop(1,hexA(c,0));ctx.fillStyle=g;ctx.beginPath();ctx.arc(x,y,rad*2.1,0,7);ctx.fill()}
   else{ctx.fillStyle="rgba(20,24,22,"+TK.shadow*.55+")";ctx.beginPath();ctx.ellipse(x,y+CS*.1,rad*1.05,rad*.95,0,0,7);ctx.fill()}
   if(drawOrg(a[6],x,y,rad,hd,c,a[6]*1.7))continue}
  const B=a[6]!==undefined,rad=CS*.34*(B?a[6]:1);
  if(B){ctx.strokeStyle=hexA(c,.3);ctx.lineWidth=1;ctx.beginPath();ctx.arc(x,y,rad*(1.25+1.5*a[8]),0,7);ctx.stroke();
   const l=Math.hypot(a[4],a[5]),ux=l?a[4]/l:1,uy=l?a[5]/l:0,L=CS*(.45+1.1*a[7]),ph=performance.now()/160;ctx.strokeStyle=hexA(c,.7);ctx.lineWidth=Math.max(1,rad*.28);ctx.lineCap="round";ctx.beginPath();
   for(let k=0;k<=8;k++){const u=k/8,w=Math.sin(ph-u*7)*CS*(.04+.1*a[7])*u,px=x-ux*(rad*.8+L*u)-uy*w,py=y-uy*(rad*.8+L*u)+ux*w;k?ctx.lineTo(px,py):ctx.moveTo(px,py)}ctx.stroke()}
  if(dark){const g=ctx.createRadialGradient(x,y,rad*.4,x,y,rad*2.1);g.addColorStop(0,hexA(c,.5));g.addColorStop(1,hexA(c,0));ctx.fillStyle=g;ctx.beginPath();ctx.arc(x,y,rad*2.1,0,7);ctx.fill()}
  else{ctx.fillStyle="rgba(20,24,22,"+TK.shadow*.55+")";ctx.beginPath();ctx.ellipse(x,y+CS*.1,rad*1.05,rad*.95,0,0,7);ctx.fill()}
  ctx.fillStyle=c;ctx.strokeStyle=TK.paper;ctx.lineWidth=CS*.06;ctx.beginPath();ctx.arc(x,y,rad,0,7);ctx.fill();ctx.stroke();
  if(a[4]!==undefined&&(a[4]||a[5])){const l=Math.hypot(a[4],a[5])||1;ctx.fillStyle=hexA(TK.paper,.92);ctx.beginPath();ctx.arc(x+a[4]/l*rad*.45,y+a[5]/l*rad*.45,rad*.22,0,7);ctx.fill()}}
 if(hover&&MODE==="live"){ctx.strokeStyle=hexA(TK.ink,.5);ctx.lineWidth=1.5;ctx.beginPath();ctx.roundRect(hover[0]*CS+1,hover[1]*CS+1,CS-2,CS-2,CS*.2);ctx.stroke()}}
const hist={};function stats(extra){const c={};agents.forEach(a=>{if(a[3])c[a[2]]=(c[a[2]]||0)+1});
 $("legend").replaceChildren(...META.species.map(s=>{const h=(hist[s.id]=hist[s.id]||[]);h.push(c[s.id]||0);if(h.length>120)h.shift();const mx=Math.max(1,...h),pts=h.map((v,i)=>(i/(Math.max(1,h.length-1))*64).toFixed(1)+","+(15-v/mx*14).toFixed(1)).join(" ");
  const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");svg.setAttribute("viewBox","0 0 64 16");svg.innerHTML='<polyline fill="none" stroke="'+s.color+'" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round" points="'+pts+'"/>';
  return el("div",{class:"sp"},el("i",{style:"background:"+s.color}),el("b",{text:s.name}),el("span",{class:"n",text:String(c[s.id]||0)}),svg)}),el("span",{class:"meta",text:extra||""}))}
const themeBtn=el("button",{text:"Light / dark",on:{click(){const r=document.documentElement,c=r.getAttribute("data-theme");const dark=c?c==="dark":matchMedia("(prefers-color-scheme:dark)").matches;r.setAttribute("data-theme",dark?"light":"dark");draw()}}});$("themeSlot").append(themeBtn);
const seg=(label,items,get,set)=>{const g=el("div",{class:"grp"},el("span",{class:"lbl",text:label}));const bs=items.map(([v,t])=>{const b=el("button",{text:t,"aria-pressed":String(get()===v),on:{click(){set(v);bs.forEach(([x,y])=>y.setAttribute("aria-pressed",String(x===get())))}}});return[v,b]});bs.forEach(([,b])=>g.append(b));return g};
addEventListener("resize",fit);
__SCRIPT__
</script></body></html>"""

REPLAY_JS = r"""
SHAPES=DATA.shapes||{};const F=DATA.frames;let i=0,playing=true,speed=1,acc=0;
const objs=[];{let cur=Uint8Array.from(DATA.obj0);objs.push(cur);for(let k=1;k<F.length;k++){cur=Uint8Array.from(cur);for(const[c,v]of F[k].d)cur[c]=v;objs.push(cur)}}
floor=Uint8Array.from(DATA.floor);
const sl=el("input",{type:"range",min:0,max:F.length-1,value:0,"aria-label":"Time",on:{input(){i=+sl.value;show()}}});
const pb=el("button",{class:"play",text:"Pause",on:{click(){playing=!playing;pb.textContent=playing?"Pause":"Play"}}});
const dock=$("dock");dock.append(el("div",{class:"grp"},pb,sl),seg("Speed",[[.5,"0.5x"],[1,"1x"],[2,"2x"],[4,"4x"]],()=>speed,v=>speed=v),
 seg("Trails",[[false,"Off"],[true,"On"]],()=>showTrails,v=>{showTrails=v;draw()}));
$("sub").textContent=META.W+" x "+META.H+" · "+F.length+" frames";
function show(){obj=objs[i];agents=F[i].a;trails=F.slice(Math.max(0,i-10),i+1).map(f=>f.a);sl.value=i;draw();stats("frame "+i+" / "+(F.length-1))}
addEventListener("keydown",e=>{if(e.code==="Space"){e.preventDefault();pb.click()}});
let last=performance.now();function loop(t){if(playing){acc+=(t-last)*speed;while(acc>=50){acc-=50;i=(i+1)%F.length}show()}last=t;requestAnimationFrame(loop)}
fit();show();requestAnimationFrame(loop);
"""

LIVE_JS = r"""
let paused=false,tool="drop",gen=DATA0.gens>0?DATA0.gens:0,src=DATA0.gens>0?"champion":"untrained",dropSp=META.species[0].id,busy=false,spd=2,tick=0;
const post=(cmd,body={})=>fetch("/api/cmd",{method:"POST",body:JSON.stringify({cmd,...body})});
const b64=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));
async function poll(){if(busy)return;busy=true;try{const r=await (await fetch("/api/state")).json();floor=b64(r.floor);obj=b64(r.obj);agents=r.agents;Object.assign(SHAPES,r.shapes||{});
 if(r.t<tick)trails=[];tick=r.t;if(r.running){trails.push(agents);if(trails.length>11)trails.shift()}
 draw();stats((r.max?"step "+r.t+" / "+r.max:"step "+r.t)+(r.running?"":" · paused"))}catch(e){}busy=false}
const pb=el("button",{class:"play",text:"Pause",on:{click(){paused=!paused;pb.textContent=paused?"Play":"Pause";post("pause",{v:paused})}}});
const rs=el("button",{text:"Restart",on:{click(){post("reset",{gen,src})}}});
const dock=$("dock");dock.append(el("div",{class:"grp"},pb,rs),seg("Speed",[[1,"1x"],[2,"2x"],[4,"4x"],[8,"8x"],[16,"16x"]],()=>spd,v=>{spd=v;post("speed",{v})}));
if(DATA0.gens>0){const lab=el("span",{class:"sub",style:"margin:0 0 0 10px",text:"gen "+gen});
 const g=el("input",{type:"range",min:1,max:DATA0.gens,value:gen,"aria-label":"Generation",on:{input(){gen=+g.value;lab.textContent="gen "+gen},change(){post("reset",{gen,src})}}});
 dock.append(seg("Brains",[["champion","Champions"],["typical","Typical"],["untrained","Untrained"]],()=>src,v=>{src=v;post("reset",{gen,src})}),el("div",{class:"grp"},el("span",{class:"lbl",text:"Generation"}),g,lab))}
dock.append(seg("Trails",[[false,"Off"],[true,"On"]],()=>showTrails,v=>{showTrails=v;draw()}));
const tools=[["drop","Drop 10 agents"],["erase","Erase"],...META.mats.map(m=>["m"+m.id,m.name])];
dock.append(seg("Click to",tools,()=>tool,v=>tool=v));
if(META.species.length>1)dock.append(seg("Species",META.species.map(s=>[s.id,s.name]),()=>dropSp,v=>dropSp=v));
let down=false;const pt=e=>{const r=cv.getBoundingClientRect();return[Math.floor((e.clientX-r.left)/r.width*W),Math.floor((e.clientY-r.top)/r.height*H)]};
function act(e,first){const[x,y]=pt(e);if(x<0||y<0||x>=W||y>=H)return;if(tool==="drop"){if(first)post("drop",{x,y,sp:dropSp})}else post("paint",{x,y,m:tool==="erase"?0:+tool.slice(1)})}
cv.addEventListener("pointerdown",e=>{down=true;cv.setPointerCapture(e.pointerId);act(e,true)});
cv.addEventListener("pointermove",e=>{hover=pt(e);if(down&&tool!=="drop")act(e,false)});cv.addEventListener("pointerup",()=>down=false);cv.addEventListener("pointerleave",()=>{hover=null});
addEventListener("keydown",e=>{if(e.code==="Space"){e.preventDefault();pb.click()}if(e.key==="r")rs.click()});
$("sub").textContent=META.W+" x "+META.H+" · "+(DATA0.gens?DATA0.gens+" generations trained":"untrained")+" · space pauses, r restarts";
fit();setInterval(poll,45);
"""


def _page(world, title: str, mode: str, script: str, data_js: str, morph: bool = False) -> str:
    meta = _world_json(world); meta["morph"] = bool(morph)
    return (PAGE.replace("__TITLE__", title).replace("__META__", json.dumps(meta))
            .replace("__MODE__", mode).replace("__SCRIPT__", data_js + script))


# ---------------------------------------------------------------------------------------- replay
def export_replay(sim: Sim, path: str, *, steps: Optional[int] = None, every: Optional[int] = None,
                  title: str = "evolab replay") -> str:
    """Record ``steps`` (defaulting to the full episode horizon) of ``sim`` into one standalone .html file."""
    if steps is None:
        steps = sim.max_steps if (not sim.open_cfg and 0 < sim.max_steps < 10_000) else 300
    steps = max(1, int(steps))
    if every is None:
        every = 1 if steps <= 350 else max(1, (steps + 349) // 350)
    every = max(1, int(every))
    frames, prev, shapes = [], sim.obj.copy(), {}
    obj0 = sim.obj.tolist()
    for t in range(steps):
        sim.step()
        if t % every and t != steps - 1:
            continue
        n = sim.n
        a = [[round(float(sim.x[i]), 2), round(float(sim.y[i]), 2), int(sim.sp[i]), int(sim.alive[i]), round(float(sim.vx[i]), 2), round(float(sim.vy[i]), 2)] + _body(sim, i) for i in range(n)]
        shapes.update(_shapes(sim, np.flatnonzero(sim.alive[:n])))
        ch = np.flatnonzero(prev != sim.obj)
        frames.append(dict(a=a, d=[[int(c), int(sim.obj[c])] for c in ch]))
        prev = sim.obj.copy()
    data = dict(frames=frames, obj0=obj0, floor=sim.floor.tolist(), shapes=shapes)
    html = _page(sim.world, title, "replay", REPLAY_JS, "const DATA=" + json.dumps(data, separators=(",", ":")) + ";", getattr(sim.spec.body, "is_morph", False))
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    return path


# ---------------------------------------------------------------------------------------- live
class Playground:
    """A local web app around an :class:`Experiment`. ``.url`` to open it, ``.stop()`` to end it."""

    def __init__(self, exp, port: int = 0, host: str = "127.0.0.1"):
        self.exp, self.lock = exp, threading.RLock()
        self.running, self.speed, self.alive = True, 2, True
        self.gens = len(exp.history)
        self.sim = self._make(-1 if self.gens else None, "champion")
        pg = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass

            def _send(self, body: bytes, ctype="application/json"):
                self.send_response(200); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(body)

            def do_GET(self):
                if self.path.startswith("/api/state"):
                    self._send(json.dumps(pg.state()).encode())
                else:
                    self._send(pg.html().encode(), "text/html; charset=utf-8")

            def do_POST(self):
                n = int(self.headers.get("Content-Length", 0))
                pg.command(json.loads(self.rfile.read(n) or b"{}"))
                self._send(b"{}")

        self.server = ThreadingHTTPServer((host, port), H)
        self.url = f"http://{host}:{self.server.server_address[1]}/"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        threading.Thread(target=self._loop, daemon=True).start()

    # -- sim control
    def _make(self, gen, src):
        e = self.exp
        if e.mode == "open":
            return e.last_open or e._sim([(s, e.spec.random_genomes(s.count, e.rng)) for s in e.world.species_list], steps=10 ** 9, open_mode=True)
        if gen is None or src == "untrained" or not e.history:
            return e.simulate(None)
        return e.simulate(gen, source="typical" if src == "typical" else "champion")

    def _loop(self):
        while self.alive:
            t0 = time.time()
            with self.lock:
                if self.running:
                    for _ in range(self.speed):
                        self.sim.step()
                    s = self.sim
                    if not s.open_cfg and (s.t >= s.max_steps or s.alive_count == 0):
                        pass   # hold the last frame until restart; the page shows "step N/N"
            time.sleep(max(0.0, 1 / 30 - (time.time() - t0)))

    def state(self) -> dict:
        with self.lock:
            s = self.sim
            n = s.n
            ag = [[round(float(s.x[i]), 2), round(float(s.y[i]), 2), int(s.sp[i]), int(s.alive[i]), round(float(s.vx[i]), 2), round(float(s.vy[i]), 2)] + _body(s, i) for i in range(n)]
            return dict(t=s.t, max=None, open=bool(s.open_cfg), running=self.running, agents=ag, shapes=_shapes(s, np.flatnonzero(s.alive[:n])),
                        floor=base64.b64encode(s.floor.astype(np.uint8).tobytes()).decode(),
                        obj=base64.b64encode(s.obj.astype(np.uint8).tobytes()).decode())

    def command(self, c: dict):
        with self.lock:
            k, e = c.get("cmd"), self.exp
            if k == "pause": self.running = not c.get("v", False)
            elif k == "speed": self.speed = int(c["v"])
            elif k == "reset":
                g = int(c.get("gen", self.gens)) - 1 if self.gens else None
                self.sim = self._make(g, c.get("src", "champion"))
            elif k == "paint":
                m = int(c["m"]); x, y = int(c["x"]), int(c["y"])
                if 0 <= x < e.world.W and 0 <= y < e.world.H:
                    w, i = e.world, int(c["y"]) * e.world.W + int(c["x"])
                    if m == 0:
                        w.obj[y, x] = 0; self.sim.obj[i] = 0
                    else:
                        mat = w.materials[m - 1]
                        if mat.floor: w.floor[y, x] = m; self.sim.floor[i] = m
                        else: w.obj[y, x] = m; self.sim.obj[i] = m
                    w._touch()
            elif k == "drop":
                sp = e.world.species_list[[s.id for s in e.world.species_list].index(int(c["sp"]))]
                x, y = int(c["x"]), int(c["y"])
                for _ in range(10):
                    px, py = x + .5 + (e.rng.random() - .5) * 1.4, y + .5 + (e.rng.random() - .5) * 1.4
                    if self.sim._blocked(np.array([px]), np.array([py]), np.array([0]))[0]: continue
                    if self.gens and e.mode != "open":
                        g = e.history[-1][sp].champion
                    elif e.mode == "open" and self.sim.n:
                        j = self.sim.indices(sp); g = self.sim.G[j[0]] if len(j) else e.spec.random_genomes(1, e.rng)[0]
                    else:
                        g = e.spec.random_genomes(1, e.rng)[0]
                    self.sim.add_agent(e.spec.mutate(g[None], e.rng, "gentle")[0], sp, px, py)

    def html(self) -> str:
        data = f"const DATA0={{gens:{self.gens}}};"
        return _page(self.exp.world, "evolab", "live", LIVE_JS, data, getattr(self.exp.spec.body, "is_morph", False))

    def stop(self):
        self.alive = False
        self.server.shutdown()

    def _repr_html_(self):  # Jupyter
        return f'<iframe src="{self.url}" width="100%" height="780" style="border:0"></iframe>'

    def __repr__(self):
        return f"Playground({self.url})"


def serve(exp, *, port: int = 0, open_browser: bool = True, block: bool = False) -> Playground:
    """Start the interactive playground. In a notebook, just leave the returned object as the last expression."""
    pg = Playground(exp, port)
    if open_browser:
        try: webbrowser.open(pg.url)
        except Exception: pass
    print(f"evolab playground: {pg.url}")
    if block:
        try:
            while True: time.sleep(1)
        except KeyboardInterrupt:
            pg.stop()
    return pg
