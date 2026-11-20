"""Interactive tools: self-contained HTML pages (no network, no libraries) with hover, click, keyboard and zoom, in the same design system.
They open anywhere, embed in a report with the 'interactive' block, and can be published as an artifact."""
from __future__ import annotations
import html, json, math
from . import design as dz, fonts
from .diagrams import layout_graph, validate_graph, overlaps
from ._core import ToolCollection, Workspace, err, finite, parse_json

BASE_CSS = """
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--canvas);color:var(--ink);font:400 16px/1.5 var(--font-text);-webkit-font-smoothing:antialiased}
.wrap{max-width:1100px;margin:0 auto;padding:clamp(24px,5vw,64px) clamp(16px,3vw,32px) 64px}
h1{font:var(--w-display) clamp(1.6rem,3.6vw,2.4rem)/var(--lead-display) var(--font-display);letter-spacing:var(--track-display);margin:0 0 .3em;text-wrap:balance}
.sub{color:var(--muted);margin:0 0 1.6em;max-width:70ch}
.card{background:var(--surface);border-radius:var(--r-xl);padding:clamp(12px,2vw,24px);position:relative}
button{font:inherit;color:inherit;cursor:pointer;border:0}button:focus-visible,[tabindex]:focus-visible{outline:2px solid var(--accent);outline-offset:3px;border-radius:var(--r-sm)}
.legend{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 14px}
.chip{display:inline-flex;align-items:center;gap:8px;background:var(--surface2);padding:.45em 1em;border-radius:var(--r-pill);font-size:.88rem;font-weight:500;transition:opacity .15s}
.chip i{width:10px;height:10px;border-radius:50%;display:inline-block}.chip[aria-pressed=false]{opacity:.45}
.src{color:var(--muted);font-size:.84rem;margin:14px 4px 0}
details{margin-top:18px;color:var(--ink2)}summary{cursor:pointer;color:var(--muted);font-size:.9rem;padding:.3em 0}
table{border-collapse:collapse;width:100%;font-size:.9rem;margin-top:8px}th,td{text-align:right;padding:.5em .8em;border-top:1px solid var(--line)}th:first-child,td:first-child{text-align:left}th{color:var(--muted);font-weight:500}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
"""

CHART_CSS = """
#plot{position:relative}#plot svg{display:block;width:100%;height:auto;overflow:visible;touch-action:pan-y}
.tick{fill:var(--muted);font:500 12px var(--font-text)}.axl{fill:var(--muted);font:500 12.5px var(--font-text)}
.grid{stroke:var(--line);stroke-width:1}.base{stroke:var(--muted);stroke-width:1;opacity:.5}
.rule{stroke:var(--ink2);stroke-width:1;stroke-dasharray:3 4;opacity:.7}
.vl{fill:var(--ink2);font:600 12.5px var(--font-text)}
#tip{position:absolute;pointer-events:none;background:var(--ink);color:var(--canvas);border-radius:var(--r-md);padding:10px 14px;font-size:13.5px;line-height:1.45;opacity:0;transition:opacity .12s;white-space:nowrap;z-index:5;min-width:96px}
#tip b{display:block;font-weight:600;margin-bottom:3px}#tip div{display:flex;align-items:center;gap:8px;justify-content:space-between}#tip i{width:8px;height:8px;border-radius:50%;display:inline-block;margin-right:6px}#tip span{font-variant-numeric:tabular-nums;font-weight:600}
"""

CHART_JS = r"""
(()=>{const D=JSON.parse(document.getElementById('data').textContent),root=document.getElementById('plot'),tip=document.getElementById('tip'),NS='http://www.w3.org/2000/svg';
const hidden=new Set();let hover=null;const nf=new Intl.NumberFormat(undefined,{maximumFractionDigits:D.decimals});const fmt=v=>nf.format(v)+D.unit;
const el=(n,a={},p)=>{const e=document.createElementNS(NS,n);for(const k in a)e.setAttribute(k,a[k]);if(p)p.appendChild(e);return e};
function nice(lo,hi,n=5){if(lo===hi){hi=lo+1}const s=(hi-lo)/n,m=Math.pow(10,Math.floor(Math.log10(s))),f=s/m,st=(f<1.5?1:f<3?2:f<7?5:10)*m;const a=Math.floor(lo/st)*st,b=Math.ceil(hi/st)*st,t=[];for(let v=a;v<=b+st/2;v+=st)t.push(+v.toPrecision(12));return{lo:a,hi:b,t}}
const vis=()=>D.series.map((s,i)=>({...s,i})).filter(s=>!hidden.has(s.i));
function draw(){root.innerHTML='';const W=Math.max(300,root.clientWidth),H=Math.round(Math.max(260,Math.min(W*.5,440))),m={l:46,r:18,t:D.ylabel?30:14,b:D.xlabel?52:34};
const svg=el('svg',{viewBox:`0 0 ${W} ${H}`,role:'img','aria-label':D.title,tabindex:0},root),pw=W-m.l-m.r,ph=H-m.t-m.b,V=vis();
const all=[];V.forEach(s=>(D.kind==='scatter'?s.y:s.y).forEach(v=>v!=null&&all.push(v)));let lo=Math.min(...all),hi=Math.max(...all);if(D.kind==='bar'||D.zero){lo=Math.min(lo,0);hi=Math.max(hi,0)}if(!isFinite(lo)){lo=0;hi=1}
const Y=nice(lo,hi),y=v=>m.t+ph-(v-Y.lo)/(Y.hi-Y.lo)*ph;
Y.t.forEach(v=>{el('line',{x1:m.l,x2:W-m.r,y1:y(v),y2:y(v),class:v===0&&Y.lo<0?'base':'grid'},svg);const t=el('text',{x:m.l-10,y:y(v)+4,'text-anchor':'end',class:'tick'},svg);t.textContent=nf.format(v)});
if(D.ylabel){const t=el('text',{x:m.l-10,y:14,'text-anchor':'start',class:'axl'},svg);t.textContent=D.ylabel}
let X,xs,bw;const n=D.cats?D.cats.length:0;
if(D.kind==='scatter'){const xv=[];V.forEach(s=>s.x.forEach(v=>xv.push(v)));const XN=nice(Math.min(...xv),Math.max(...xv));X=v=>m.l+(v-XN.lo)/(XN.hi-XN.lo)*pw;XN.t.forEach(v=>{const t=el('text',{x:X(v),y:H-m.b+20,'text-anchor':'middle',class:'tick'},svg);t.textContent=nf.format(v)});
V.forEach(s=>s.x.forEach((xv_,k)=>{const c=el('circle',{cx:X(xv_),cy:y(s.y[k]),r:5.5,'data-s':s.i,'data-k':k,style:`fill:${s.color};fill-opacity:.85;stroke:var(--surface);stroke-width:1.5;transition:r .12s`},svg)}))}
else{const num=D.xnum;if(D.kind==='bar'){bw=pw/n;xs=i=>m.l+bw*(i+.5)}else if(num){const a=Math.min(...D.xnum),b=Math.max(...D.xnum);xs=i=>m.l+(D.xnum[i]-a)/((b-a)||1)*pw}else xs=i=>m.l+(n>1?pw*i/(n-1):pw/2);
const step=Math.ceil(n/Math.max(2,Math.floor(pw/80)));D.cats.forEach((c,i)=>{if(i%step===0||i===n-1){const t=el('text',{x:xs(i),y:H-m.b+20,'text-anchor':D.kind==='line'&&i===0&&n>2?'start':'middle',class:'tick'},svg);t.textContent=c}});
if(D.kind==='bar'){const k=V.length,gw=Math.min(bw*.7,72*k),w=gw/k;V.forEach((s,si)=>s.y.forEach((v,i)=>{if(v==null)return;const x0=xs(i)-gw/2+si*w+(k>1?2:0),h=Math.abs(y(v)-y(0)),r=Math.min(10,w/2.2),top=v>=0?y(v):y(0),dim=D.highlight!=null&&D.cats[i]!==D.highlight;
const rr=el('rect',{x:x0,y:top,width:Math.max(2,w-(k>1?4:0)),height:Math.max(1,h),rx:r,'data-i':i,style:`fill:${s.color};${dim?'opacity:.3':''}`},svg);
if(k===1&&n<=14){const t=el('text',{x:x0+(w)/2,y:v>=0?top-8:top+h+16,'text-anchor':'middle',class:'vl'},svg);t.textContent=fmt(v)}}))}
else V.forEach(s=>{let d='';s.y.forEach((v,i)=>{if(v!=null)d+=(d?'L':'M')+xs(i).toFixed(1)+' '+y(v).toFixed(1)});el('path',{d,fill:'none',style:`stroke:${s.color}`,'stroke-width':2.75,'stroke-linecap':'round','stroke-linejoin':'round'},svg);
const last=s.y.length-1;if(s.y[last]!=null)el('circle',{cx:xs(last),cy:y(s.y[last]),r:4.5,style:`fill:${s.color}`},svg)})}
if(D.xlabel){const t=el('text',{x:m.l+pw/2,y:H-8,'text-anchor':'middle',class:'axl'},svg);t.textContent=D.xlabel}
const rule=el('line',{class:'rule',y1:m.t,y2:m.t+ph,opacity:0},svg),dots=el('g',{},svg);
function show(i,px,py,html_){tip.innerHTML=html_;tip.style.opacity=1;const w=tip.offsetWidth,h=tip.offsetHeight;let x=px+16;if(x+w>W-4)x=px-w-16;tip.style.left=Math.max(4,x)+'px';tip.style.top=Math.max(0,Math.min(py-h/2,H-h))+'px'}
function hide(){tip.style.opacity=0;rule.setAttribute('opacity',0);dots.innerHTML='';svg.querySelectorAll('circle[data-s]').forEach(c=>c.setAttribute('r',5.5));svg.querySelectorAll('rect[data-i]').forEach(r=>r.style.filter='')}
function at(i){if(i<0||i>=n)return;const rows=V.map(s=>`<div><em style="font-style:normal"><i style="background:${s.color}"></i>${s.name}</em><span>${s.y[i]==null?'–':fmt(s.y[i])}</span></div>`).join('');
dots.innerHTML='';if(D.kind==='line'){rule.setAttribute('x1',xs(i));rule.setAttribute('x2',xs(i));rule.setAttribute('opacity',1);V.forEach(s=>{if(s.y[i]!=null)el('circle',{cx:xs(i),cy:y(s.y[i]),r:6,style:`fill:${s.color};stroke:var(--surface);stroke-width:2.5`},dots)})}
else svg.querySelectorAll('rect[data-i]').forEach(r=>r.style.filter=+r.dataset.i===i?'none':'');
show(i,xs(i),m.t+ph/2,`<b>${D.cats[i]}</b>${rows}`)}
function near(ev){const r=svg.getBoundingClientRect(),px=(ev.clientX-r.left)*W/r.width,py=(ev.clientY-r.top)*H/r.height;return[px,py]}
svg.addEventListener('pointermove',ev=>{const[px,py]=near(ev);if(D.kind==='scatter'){let best=null,bd=900;svg.querySelectorAll('circle[data-s]').forEach(c=>{const d=(c.getAttribute('cx')-px)**2+(c.getAttribute('cy')-py)**2;if(d<bd){bd=d;best=c}});svg.querySelectorAll('circle[data-s]').forEach(c=>c.setAttribute('r',5.5));if(!best){hide();return}best.setAttribute('r',8);const s=D.series[best.dataset.s],k=+best.dataset.k;show(0,+best.getAttribute('cx'),+best.getAttribute('cy'),`<b>${s.name}</b><div><em style="font-style:normal">${D.xlabel||'x'}</em><span>${fmt0(s.x[k])}</span></div><div><em style="font-style:normal">${D.ylabel||'y'}</em><span>${fmt(s.y[k])}</span></div>${s.labels&&s.labels[k]?`<div>${s.labels[k]}</div>`:''}`)}
else{let bi=0,bd=1e9;for(let i=0;i<n;i++){const d=Math.abs(xs(i)-px);if(d<bd){bd=d;bi=i}}hover=bi;at(bi)}});
const fmt0=v=>nf.format(v);svg.addEventListener('pointerleave',()=>{hover=null;hide()});
svg.addEventListener('keydown',ev=>{if(D.kind==='scatter')return;if(ev.key==='ArrowRight'||ev.key==='ArrowLeft'){ev.preventDefault();hover=Math.max(0,Math.min(n-1,(hover==null?(ev.key==='ArrowRight'?-1:n):hover)+(ev.key==='ArrowRight'?1:-1)));at(hover)}if(ev.key==='Escape'){hover=null;hide()}});}
const lg=document.getElementById('legend');if(D.series.length>1){D.series.forEach((s,i)=>{const b=document.createElement('button');b.className='chip';b.setAttribute('aria-pressed','true');b.innerHTML=`<i style="background:${s.color}"></i>${s.name}`;b.onclick=()=>{hidden.has(i)?hidden.delete(i):hidden.add(i);if(hidden.size===D.series.length){hidden.clear()}[...lg.children].forEach((c,k)=>c.setAttribute('aria-pressed',!hidden.has(k)));draw()};lg.appendChild(b)})}
draw();new ResizeObserver(draw).observe(root);})();
"""

DIAGRAM_CSS = """
.stage{display:grid;grid-template-columns:minmax(0,1fr);gap:16px}@media(min-width:900px){.stage.side{grid-template-columns:minmax(0,1fr) 300px}}
.viewport{background:var(--surface);border-radius:var(--r-xl);overflow:hidden;position:relative;cursor:grab;touch-action:none;max-height:78vh;align-self:start}.viewport.drag{cursor:grabbing}
.viewport svg{display:block;width:100%;height:100%}
.node{cursor:pointer;transition:opacity .15s}.node .nbox{transition:stroke-width .15s}.node.sel .nbox{stroke:var(--accent);stroke-width:3.5}.dim{opacity:.16}.edge{transition:opacity .15s}
.node:focus{outline:none}.node:focus-visible .nbox{stroke:var(--ink);stroke-width:3}
.tools{position:absolute;right:14px;bottom:14px;display:flex;gap:6px}.tools button{width:38px;height:38px;border-radius:50%;background:var(--surface2);font-size:18px;font-weight:600;line-height:1}.tools button:hover{background:var(--accent-soft)}
.hint{position:absolute;left:18px;bottom:14px;font-size:.8rem;color:var(--muted);pointer-events:none}
.panel{background:var(--surface);border-radius:var(--r-xl);padding:24px;align-self:start}.panel h2{font:var(--w-display) 1.4rem/1.15 var(--font-display);letter-spacing:var(--track-display);margin:0 0 .4em}
.panel p{color:var(--ink2);margin:0 0 1em;font-size:.95rem}.panel h3{font:600 .8rem var(--font-text);color:var(--muted);margin:1.4em 0 .5em;letter-spacing:.02em}
.panel .links{display:flex;flex-wrap:wrap;gap:6px}.panel .links button{background:var(--surface2);padding:.4em .9em;border-radius:var(--r-pill);font-size:.85rem;font-weight:500}.panel .links button:hover{background:var(--accent-soft)}
.empty{color:var(--muted);font-size:.95rem}
"""

DIAGRAM_JS = r"""
(()=>{const NODES=JSON.parse(document.getElementById('data').textContent),vp=document.getElementById('vp'),svg=vp.querySelector('svg'),panel=document.getElementById('panel');
const nodeEls=new Map([...svg.querySelectorAll('g.node')].map(g=>[g.dataset.id,g])),edges=[...svg.querySelectorAll('g.edge')],gr=[...svg.querySelectorAll('g.group')];
const out={},inn={};NODES.forEach(n=>{out[n.id]=[];inn[n.id]=[]});edges.forEach(e=>{out[e.dataset.from].push(e.dataset.to);inn[e.dataset.to].push(e.dataset.from)});
const byId=Object.fromEntries(NODES.map(n=>[n.id,n]));let sel=null;
const near=id=>new Set([id,...out[id],...inn[id]]);
function focus(id){if(!id){nodeEls.forEach(g=>g.classList.remove('dim'));edges.forEach(e=>e.classList.remove('dim'));return}const s=near(id);nodeEls.forEach((g,k)=>g.classList.toggle('dim',!s.has(k)));edges.forEach(e=>e.classList.toggle('dim',!(e.dataset.from===id||e.dataset.to===id)))}
let onSel=()=>{};function choose(id){sel=id;onSel(id);nodeEls.forEach((g,k)=>g.classList.toggle('sel',k===id));focus(id);if(!panel)return;if(!id){panel.innerHTML='<p class="empty">Select a step to see what it does and what it connects to.</p>';return}
const n=byId[id],link=a=>a.length?`<div class="links">${a.map(x=>`<button data-go="${x}">${byId[x].label}</button>`).join('')}</div>`:'<p class="empty">none</p>';
panel.innerHTML=`<h2>${n.label}</h2>${n.detail?`<p>${n.detail}</p>`:''}${n.info?`<p>${n.info}</p>`:''}<h3>COMES FROM</h3>${link(inn[id])}<h3>GOES TO</h3>${link(out[id])}`;panel.querySelectorAll('[data-go]').forEach(b=>b.onclick=()=>choose(b.dataset.go))}
nodeEls.forEach((g,id)=>{g.setAttribute('tabindex',0);g.setAttribute('role','button');g.setAttribute('aria-label',byId[id].label);g.addEventListener('pointerenter',()=>{if(!sel)focus(id)});g.addEventListener('pointerleave',()=>{if(!sel)focus(null)});
g.addEventListener('click',ev=>{ev.stopPropagation();choose(sel===id?null:id)});g.addEventListener('keydown',ev=>{if(ev.key==='Enter'||ev.key===' '){ev.preventDefault();choose(sel===id?null:id)}if(ev.key==='Escape')choose(null)})});
vp.addEventListener('click',()=>choose(null));
const full=svg.getAttribute('viewBox').split(' ').map(Number),red=matchMedia('(prefers-reduced-motion:reduce)').matches;svg.setAttribute('preserveAspectRatio','xMidYMid meet');
const ar=()=>vp.clientWidth/Math.max(1,vp.clientHeight),set=()=>svg.setAttribute('viewBox',vb.map(v=>v.toFixed(1)).join(' '));
function boxFor(x,y,w,h){const a=ar();let W=w,H=h;if(W/H<a)W=H*a;else H=W/a;return[x+w/2-W/2,y+h/2-H/2,W,H]}
let vb=boxFor(...full),anim=0;set();
function go(t){cancelAnimationFrame(anim);if(red){vb=t;set();return}const s=[...vb],t0=performance.now(),f=now=>{const k=Math.min(1,(now-t0)/300),e=1-Math.pow(1-k,3);vb=s.map((v,i)=>v+(t[i]-v)*e);set();if(k<1)anim=requestAnimationFrame(f)};anim=requestAnimationFrame(f)}
const fit=()=>go(boxFor(...full));
function zoom(f,cx=.5,cy=.5){const W=Math.max(full[2]/8,Math.min(full[2]*1.3,vb[2]*f)),H=W/ar();vb=[vb[0]+(vb[2]-W)*cx,vb[1]+(vb[3]-H)*cy,W,H];set()}
function frame(id){const ids=[...near(id)];let x0=1e9,y0=1e9,x1=-1e9,y1=-1e9;ids.forEach(k=>{const b=nodeEls.get(k).getBBox();x0=Math.min(x0,b.x);y0=Math.min(y0,b.y);x1=Math.max(x1,b.x+b.width);y1=Math.max(y1,b.y+b.height)});const p=70;let w=x1-x0+2*p,h=y1-y0+2*p;const mw=Math.min(full[2],520);if(w<mw){x0-=(mw-w)/2;w=mw}const mh=w/ar();if(h<mh){y0-=(mh-h)/2;h=mh}go(boxFor(x0-p,y0-p,w,h))}
document.getElementById('zin').onclick=e=>{e.stopPropagation();zoom(.8)};document.getElementById('zout').onclick=e=>{e.stopPropagation();zoom(1.25)};document.getElementById('fit').onclick=e=>{e.stopPropagation();fit()};
addEventListener('resize',()=>{vb=boxFor(vb[0]+vb[2]/2-vb[2]/2,vb[1],vb[2],vb[3]);set()});
vp.addEventListener('wheel',ev=>{if(!(ev.ctrlKey||ev.metaKey))return;ev.preventDefault();const r=vp.getBoundingClientRect();zoom(ev.deltaY>0?1.1:.9,(ev.clientX-r.left)/r.width,(ev.clientY-r.top)/r.height)},{passive:false});
let dr=null,moved=false;vp.addEventListener('pointerdown',ev=>{if(ev.target.closest('.tools')||ev.target.closest('.node'))return;dr={x:ev.clientX,y:ev.clientY,vb:[...vb]};moved=false;vp.classList.add('drag');vp.setPointerCapture(ev.pointerId)});
vp.addEventListener('pointermove',ev=>{if(!dr)return;const r=vp.getBoundingClientRect(),k=vb[2]/r.width;if(Math.abs(ev.clientX-dr.x)+Math.abs(ev.clientY-dr.y)>3)moved=true;vb[0]=dr.vb[0]-(ev.clientX-dr.x)*k;vb[1]=dr.vb[1]-(ev.clientY-dr.y)*k;set()});
vp.addEventListener('pointerup',()=>{dr=null;vp.classList.remove('drag')});vp.addEventListener('click',ev=>{if(moved){ev.stopImmediatePropagation();moved=false}},true);onSel=id=>{if(id)frame(id);else fit()};choose(null)})();
"""


def _page(d, title, body, css_extra, js, subtitle="", data=None, lang="en"):
    css = d.css(embed_fonts=True, with_dark_pair=True) + f":root{{--w-display:{d.pairing['display_weight']}}}" + BASE_CSS + css_extra
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark"><title>{html.escape(title)}</title>'
            f'<style>{css}</style></head><body><div class="wrap"><h1>{html.escape(title)}</h1>' + (f'<p class="sub">{html.escape(subtitle)}</p>' if subtitle else "") + f'{body}</div>'
            f'<script id="data" type="application/json">{blob}</script><script>{js}</script></body></html>')


def build(root) -> ToolCollection:
    ws = root if isinstance(root, Workspace) else Workspace(root); tc = ToolCollection()

    @tc
    def make_interactive_diagram(path: str, spec_json: str, title: str, subtitle: str = "", direction: str = "LR", theme: str = "fog", style_json: str = "", show_panel: bool = True) -> dict:
        """Build an interactive diagram page: hover a step to light up what it connects to, click it for details and jump along connections, drag to pan, Ctrl+scroll or buttons to zoom,
        keyboard accessible. Same node and edge spec as make_diagram, plus an optional long "info" text per node that appears in the detail panel. One self-contained .html file.

        Args:
            path: Output .html path inside the workspace.
            spec_json: JSON object {"nodes": [{"id","label","detail","info","kind": default|accent|muted|good|warn|bad,"group","shape","layer"}], "edges": [{"from","to","label","style"}], "groups": [{"id","label"}]}.
            title: Page headline, a sentence that states the point.
            subtitle: Optional line under the title.
            direction: LR or TD.
            theme: Built-in theme or saved theme. The page follows the reader's light or dark setting.
            style_json: Optional one-off token overrides.
            show_panel: Show the detail panel beside the diagram. Turn off for a pure explorable picture.
        """
        spec, e = parse_json(spec_json, "spec_json")
        if e: return e
        bad = validate_graph(spec)
        if bad: return err("bad_spec", bad)
        if direction not in ("LR", "TD"): return err("bad_option", "direction is LR or TD")
        try: p = ws.out(path, ".html"); d = dz.resolve(ws, theme, style_json)
        except ValueError as ex: return err("bad_input", str(ex))
        sc, meta = layout_graph(d, spec, direction, "", "surface"); svg = sc.svg(embed_fonts=False, title=title)
        panel = '<aside class="panel" id="panel" aria-live="polite"></aside>' if show_panel else ""
        ratio = min(max(meta["size"][0] / meta["size"][1], 1.3), 2.0); side = show_panel and ratio < 1.75
        body = (f'<div class="stage{" side" if side else ""}"><div class="viewport" id="vp" style="aspect-ratio:{ratio:.2f}">{svg}<span class="hint">Click a step. Drag to pan. Ctrl + scroll to zoom.</span>'
                f'<div class="tools"><button id="zin" aria-label="Zoom in">+</button><button id="zout" aria-label="Zoom out">&minus;</button><button id="fit" aria-label="Fit to view" style="font-size:13px">fit</button></div></div>{panel}</div>')
        data = [dict(id=n["id"], label=n["label"], detail=n.get("detail", ""), info=n.get("info", "")) for n in spec["nodes"]]
        doc = _page(d, title, body, DIAGRAM_CSS, DIAGRAM_JS, subtitle, data); p.write_text(doc, encoding="utf-8")
        probs = list(meta["problems"]) + [f"nodes '{a}' and '{b}' overlap" for a, b in overlaps(meta)]
        for n in data:                                                                  # text is inserted into the panel as HTML: escape it
            n["label"] = html.escape(n["label"]); n["detail"] = html.escape(n["detail"]); n["info"] = html.escape(n["info"])
        doc = _page(d, title, body, DIAGRAM_CSS, DIAGRAM_JS, subtitle, data); p.write_text(doc, encoding="utf-8")
        return dict(ok=True, path=ws.rel(p), size_kb=round(len(doc) / 1024), nodes=len(spec["nodes"]), problems=probs)

    @tc
    def make_interactive_chart(path: str, title: str, kind: str, series_json: str, x_label: str = "", y_label: str = "", x_json: str = "", subtitle: str = "", source: str = "",
                               unit: str = "", decimals: int = 1, highlight: str = "", theme: str = "fog", style_json: str = "") -> dict:
        """Build an interactive chart page: hover or touch for exact values in a tooltip, arrow keys to step through points, click legend chips to hide or show series, responsive,
        with a data table underneath for screen readers. One self-contained .html file; no libraries and no network.

        Args:
            path: Output .html path inside the workspace.
            title: The takeaway as a sentence, not a topic.
            kind: line, bar or scatter.
            series_json: line and bar: {series_name: [values]} (use null for a gap). scatter: {series_name: {"x": [...], "y": [...], "labels": [optional point names]}}. At most 6 series.
            x_label: Axis label for x, with units.
            y_label: Axis label for y, with units (shown above the axis).
            x_json: line and bar: JSON list of category labels or numbers shared by all series. Defaults to 1..n.
            subtitle: Optional line under the title.
            source: Optional source note under the chart.
            unit: Suffix added to values, for example % or " ms".
            decimals: Maximum decimals shown (0 to 4).
            highlight: bar with one series only: the category to emphasise; the others are muted.
            theme: Built-in theme or saved theme. Series colours come from the theme palette and the page follows the reader's light or dark setting.
            style_json: Optional one-off token overrides.
        """
        if kind not in ("line", "bar", "scatter"): return err("bad_option", "kind is line, bar or scatter")
        S, e = parse_json(series_json, "series_json")
        if e: return e
        if not isinstance(S, dict) or not 1 <= len(S) <= 6: return err("bad_series", "series_json must be an object with 1 to 6 series")
        if not isinstance(decimals, int) or not 0 <= decimals <= 4: return err("bad_option", "decimals is 0 to 4")
        try: p = ws.out(path, ".html"); d = dz.resolve(ws, theme, style_json)
        except ValueError as ex: return err("bad_input", str(ex))
        pal = [f"var(--series-{i + 1})" for i in range(len(S))]; series = []; cats = None; xnum = None
        if kind == "scatter":
            for (name, v), c in zip(S.items(), pal):
                if not isinstance(v, dict) or not isinstance(v.get("x"), list) or not isinstance(v.get("y"), list) or len(v["x"]) != len(v["y"]) or not v["x"]: return err("bad_series", f"scatter series '{name}' needs equal-length x and y lists")
                if not all(finite(a) and finite(b) for a, b in zip(v["x"], v["y"])): return err("bad_series", f"series '{name}' has non-numeric values")
                series.append(dict(name=name, color=c, x=v["x"], y=v["y"], labels=[str(x) for x in v.get("labels", [])]))
        else:
            n = None
            for (name, v), c in zip(S.items(), pal):
                if not isinstance(v, list) or not v: return err("bad_series", f"series '{name}' must be a non-empty list")
                if n is not None and len(v) != n: return err("bad_series", "all series must have the same length")
                n = len(v)
                if not all(x is None or finite(x) for x in v): return err("bad_series", f"series '{name}' has non-numeric values")
                series.append(dict(name=name, color=c, y=v))
            if x_json:
                x, e = parse_json(x_json, "x_json")
                if e: return e
                if not isinstance(x, list) or len(x) != n: return err("bad_series", "x_json must be a list with one entry per point")
            else: x = list(range(1, n + 1))
            cats = [str(a) for a in x]; xnum = x if kind == "line" and all(finite(a) for a in x) and len(set(x)) == len(x) and x == sorted(x) else None
        if highlight and (kind != "bar" or len(series) != 1 or highlight not in (cats or [])): return err("bad_option", "highlight needs a bar chart with one series and an existing category")
        data = dict(kind=kind, title=title, series=series, cats=cats, xnum=xnum, xlabel=x_label, ylabel=y_label, unit=unit, decimals=decimals, highlight=highlight or None, zero=False)
        table = ""
        if cats: table = ("<details><summary>Data table</summary><table><thead><tr><th>" + html.escape(x_label or "x") + "</th>" + "".join(f"<th>{html.escape(s['name'])}</th>" for s in series) + "</tr></thead><tbody>"
                          + "".join(f"<tr><td>{html.escape(c)}</td>" + "".join("<td>" + ("" if s['y'][i] is None else html.escape(f"{s['y'][i]:g}{unit}")) + "</td>" for s in series) + "</tr>" for i, c in enumerate(cats)) + "</tbody></table></details>")
        body = f'<div class="card"><div class="legend" id="legend"></div><div id="plot"><div id="tip" role="status"></div></div></div>' + (f'<p class="src">{html.escape(source)}</p>' if source else "") + table
        # the tooltip must live inside #plot but draw() clears #plot, so keep it outside and position over it
        body = body.replace('<div id="plot"><div id="tip" role="status"></div></div>', '<div id="plot"></div>')
        js = CHART_JS.replace("tip=document.getElementById('tip')", "tip=(()=>{let t=document.getElementById('tip');if(!t){t=document.createElement('div');t.id='tip';root.parentNode.style.position='relative';root.parentNode.appendChild(t)}return t})()")
        for sname in [s["name"] for s in series]: pass
        data["series"] = [dict(s, name=html.escape(s["name"])) for s in series]; data["cats"] = [html.escape(c) for c in cats] if cats else None
        doc = _page(d, title, body, CHART_CSS, js, subtitle, data); p.write_text(doc, encoding="utf-8")
        return dict(ok=True, path=ws.rel(p), size_kb=round(len(doc) / 1024), series=len(series), problems=[])

    return tc
