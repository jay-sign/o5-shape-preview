"""A lab report: one self-contained HTML file that tells the story of an open-ended run.

Numbers up top, what changed (with sparklines), the timeline, who lived here, who descended from whom, the replay,
and the method. Figures are drawn in both themes and swap with the page; nothing is loaded from the network.

    exp.lab_report("report.html", title="Evolving pond", epochs=[(12000, "hunters arrive")], study=study)
"""
from __future__ import annotations

import base64
import html
import io
import os
import tempfile
from typing import Optional

import numpy as np

CSS = """
:root{--bg:#F3F0E9;--paper:#FBFAF6;--ink:#1A1D1B;--mute:#7E827C;--hair:#E2DED4;--accent:#2A6FDB}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){--bg:#0E1311;--paper:#121816;--ink:#E8EFEA;--mute:#76847D;--hair:#1E2724;--accent:#6FA2FF}}
:root[data-theme=dark]{--bg:#0E1311;--paper:#121816;--ink:#E8EFEA;--mute:#76847D;--hair:#1E2724;--accent:#6FA2FF}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.6 Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;-webkit-font-smoothing:antialiased}
.wrap{max-width:1000px;margin:0 auto;padding:0 20px 90px}
header{padding:64px 0 28px}
.k{font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--mute);font-weight:600}
h1{font-size:clamp(30px,5vw,46px);line-height:1.08;letter-spacing:-.03em;margin:10px 0 10px;font-weight:650}
.sub{color:var(--mute);max-width:640px;margin:0}
nav{position:sticky;top:0;z-index:5;background:color-mix(in srgb,var(--bg) 88%,transparent);backdrop-filter:blur(8px);border-bottom:1px solid var(--hair);margin:0 -20px;padding:0 20px}
nav .in{max-width:1000px;margin:0 auto;display:flex;gap:22px;align-items:center;height:46px;overflow-x:auto;white-space:nowrap}
nav a{color:var(--mute);text-decoration:none;font-size:13px}nav a:hover{color:var(--ink)}
nav button{margin-left:auto;background:none;border:1px solid var(--hair);color:var(--mute);border-radius:999px;padding:4px 12px;font:inherit;font-size:12px;cursor:pointer}
section{padding:54px 0 0}
h2{font-size:22px;letter-spacing:-.02em;margin:6px 0 6px;font-weight:620}
p.lead{color:var(--mute);margin:0 0 22px;max-width:660px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:1px;background:var(--hair);border:1px solid var(--hair);border-radius:16px;overflow:hidden}
.card{background:var(--paper);padding:18px 18px 16px}
.card b{display:block;font-size:28px;letter-spacing:-.02em;font-weight:620;font-variant-numeric:tabular-nums}
.card span{color:var(--mute);font-size:12.5px}
table{width:100%;border-collapse:collapse;font-size:13.5px;font-variant-numeric:tabular-nums}
th{font-weight:500;color:var(--mute);text-align:left;padding:8px 10px;border-bottom:1px solid var(--hair);font-size:12px}
td{padding:9px 10px;border-bottom:1px solid var(--hair)}td.r,th.r{text-align:right}
.dot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:8px}
.fig{background:var(--paper);border:1px solid var(--hair);border-radius:16px;padding:14px;margin:0 0 18px}
.fig img{width:100%;height:auto;display:block}
.fig .d{display:none}
:root[data-theme=dark] .fig .l{display:none}:root[data-theme=dark] .fig .d{display:block}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]) .fig .l{display:none}:root:not([data-theme=light]) .fig .d{display:block}}
.cap{color:var(--mute);font-size:12.5px;margin:-6px 4px 22px}
iframe{width:100%;height:640px;border:1px solid var(--hair);border-radius:16px;background:var(--paper)}
.method{display:grid;grid-template-columns:150px 1fr;gap:8px 20px;font-size:13.5px}.method div:nth-child(odd){color:var(--mute)}
.note{border-left:2px solid var(--accent);padding:2px 0 2px 14px;color:var(--ink);margin:0 0 20px;max-width:700px}
footer{margin-top:70px;color:var(--mute);font-size:12px}
svg.sp{vertical-align:middle}
"""

JS = """
const r=document.documentElement,b=document.getElementById('tg');
try{const s=localStorage.getItem('pt-theme');if(s)r.dataset.theme=s}catch(e){}
b.onclick=()=>{const d=(r.dataset.theme||(matchMedia('(prefers-color-scheme:dark)').matches?'dark':'light'))==='dark'?'light':'dark';r.dataset.theme=d;try{localStorage.setItem('pt-theme',d)}catch(e){}};
"""


def _png(fn, exp, theme, kw) -> str:
    import matplotlib.pyplot as plt
    buf = io.BytesIO()
    fig = fn(exp, buf, theme_name=theme, **kw) if exp is not None else fn(path=buf, theme_name=theme, **kw)
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode()


def _fig(title: str, fn, caption: str = "", exp=None, **kw) -> str:
    try:
        l, d = _png(fn, exp, "light", kw), _png(fn, exp, "dark", kw)
    except Exception as e:                                      # a figure that cannot be drawn should not sink the report
        return f'<p class="cap">({html.escape(title)} unavailable: {html.escape(str(e))})</p>'
    return (f'<div class="fig"><img class="l" alt="{html.escape(title)}" src="data:image/png;base64,{l}">'
            f'<img class="d" alt="{html.escape(title)}" src="data:image/png;base64,{d}"></div>' + (f'<p class="cap">{caption}</p>' if caption else ""))


def _spark(vals, color, w=120, h=26) -> str:
    v = np.array([x for x in vals if x is not None and np.isfinite(x)], float)
    if len(v) < 2: return ""
    k = max(1, len(v) // 40)
    v = np.convolve(np.pad(v, (k // 2, k - 1 - k // 2), mode="edge"), np.ones(k) / k, "valid") if k > 1 else v
    lo, hi = v.min(), v.max()
    y = (h - 3) - (v - lo) / ((hi - lo) or 1) * (h - 6)
    pts = " ".join(f"{i / (len(v) - 1) * (w - 4) + 2:.1f},{yy:.1f}" for i, yy in enumerate(y))
    return f'<svg class="sp" width="{w}" height="{h}" viewBox="0 0 {w} {h}"><polyline points="{pts}" fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/><circle cx="{pts.split()[-1].split(",")[0]}" cy="{pts.split()[-1].split(",")[1]}" r="2.6" fill="{color}"/></svg>'


def _changes(exp, sim) -> str:
    body = exp.spec.body
    rows = []
    for sp in exp.world.species_list:
        es = [e for e in sim.log if e["n"].get(sp.id)]
        if len(es) < 4: continue
        src = "morph" if getattr(body, "is_morph", False) else "traits"
        names = [k for k in (es[0][src].get(sp.id) or {})]
        if src == "morph": names = [k for k in names if k in ("speed", "defense", "sight", "n_flagella", "n_spikes", "n_feelers", "armor", "mouth", "metab", "aspect")]
        for k in names:
            ser = [e[src][sp.id][k][0] for e in es if e[src].get(sp.id)]
            a, b = float(np.mean(ser[:3])), float(np.mean(ser[-5:]))
            rows.append((sp, k, a, b, ser))
    if not rows: return ""
    out = ['<table><tr><th>species</th><th>trait</th><th class="r">start</th><th class="r">end</th><th class="r">change</th><th>over the run</th></tr>']
    for sp, k, a, b, ser in rows:
        d = b - a
        rel = f"{d / abs(a) * 100:+.0f}%" if abs(a) > 1e-6 else f"{d:+.2f}"
        out.append(f'<tr><td><span class="dot" style="background:{sp.color}"></span>{html.escape(sp.name)}</td><td>{html.escape(k.replace("_", " "))}</td>'
                   f'<td class="r">{a:.2f}</td><td class="r">{b:.2f}</td><td class="r">{rel}</td><td>{_spark(ser, sp.color)}</td></tr>')
    return "".join(out) + "</table>"


def lab_report(exp, path: str, *, title: str = "Evolution run", subtitle: str = "", epochs=None, study=None,
               notes: Optional[str] = None, replay_steps: int = 240) -> str:
    """Write a single-file HTML report of ``exp.last_open`` (run ``exp.run_open`` first). Returns ``path``."""
    from . import plots
    from .playground import export_replay
    sim = exp.last_open
    if sim is None or not sim.log:
        raise RuntimeError("run exp.run_open(...) first")
    epochs = epochs or []
    morph = getattr(exp.spec.body, "is_morph", False)
    cards = [(f"{sim.t:,}", "steps simulated"), (f"{sim.births:,}", "births")]
    for sp in exp.world.species_list:
        ns = [e["n"].get(sp.id, 0) for e in sim.log]
        if max(ns) > 0: cards.append((f"{ns[-1]}", f"{sp.name} alive now (peak {max(ns)})"))
    cards.append((f"{exp.spec.n_brain + exp.spec.n_genes}", f"genes per individual ({exp.spec.n_brain} brain, {exp.spec.n_genes} body)"))
    secs = ["<section id='sum'><div class='k'>Summary</div><h2>The run in numbers</h2><div class='cards'>"
            + "".join(f"<div class='card'><b>{a}</b><span>{html.escape(b)}</span></div>" for a, b in cards) + "</div></section>"]
    if notes:
        secs[0] += f"<section style='padding-top:28px'><p class='note'>{html.escape(notes)}</p></section>"
    ch = _changes(exp, sim)
    if ch:
        secs.append("<section id='chg'><div class='k'>What changed</div><h2>Start versus end</h2><p class='lead'>Mean over the first three records against the last five. The line shows the whole run.</p>" + ch + "</section>")
    tl = ""
    if morph:
        tl += _fig("Organs and abilities over time", plots.plot_organs, "Left: organ counts per individual. Right: the abilities those organs add up to. Dotted lines mark changes to the world.", exp=exp, epochs=epochs)
    else:
        tl += _fig("Population", plots.plot_open, exp=exp)
        if len(exp.spec.body): tl += _fig("Traits over time", plots.plot_traits, exp=exp)
    secs.append("<section id='time'><div class='k'>Timeline</div><h2>How the bodies and abilities moved</h2>" + tl + "</section>")
    if morph:
        secs.append("<section id='bod'><div class='k'>Bodies</div><h2>Who lived here</h2><p class='lead'>Real individuals decoded from their genomes: early on, and at the end.</p>"
                    + _fig("Gallery", plots.plot_gallery, exp=exp)
                    + _fig("Typical individual over time", plots.plot_portrait, "The individual closest to the population centre at several moments.", exp=exp)
                    + _fig("Trade-offs", plots.plot_tradeoffs, "Each dot is an individual at one moment; pale is early, saturated is late.", exp=exp) + "</section>")
    secs.append("<section id='lin'><div class='k'>Lineages</div><h2>Who descended from whom</h2><p class='lead'>Each band is one founder's family. A band that swallows the plot is a selective sweep; many thin bands means diversity.</p>"
                + _fig("Lineages", plots.plot_lineages, exp=exp, epochs=epochs) + "</section>")
    if study is not None:
        st = "<section id='study'><div class='k'>Replication</div><h2>Is it real? Several seeds, with a control</h2><p class='lead'>One run is an anecdote. These are repeated runs per condition; bands are 95% intervals of the mean.</p>"
        for m in getattr(study, "report_metrics", ["cells"]):
            for sid in study.species:
                st += _fig(f"{m}", study.plot, metric=m, species=sid)
        st += f"<pre style='font:12.5px/1.5 ui-monospace,Menlo,monospace;color:var(--mute);white-space:pre-wrap'>{html.escape(study.compare('cells', next(iter(study.species.values()))))}</pre></section>"
        secs.append(st)
    tmp = tempfile.NamedTemporaryFile(suffix=".html", delete=False); tmp.close()
    export_replay(sim, tmp.name, steps=replay_steps, title=title)
    rp = open(tmp.name, encoding="utf-8").read(); os.unlink(tmp.name)
    secs.append("<section id='rep'><div class='k'>Replay</div><h2>The final population, moving</h2><p class='lead'>The last state of the run, stepped forward. Drag the slider, or press space.</p>"
                f"<iframe title='replay' srcdoc=\"{html.escape(rp, quote=True)}\"></iframe></section>")
    meth = [("world", f"{exp.world.W} x {exp.world.H} cells"), ("species", ", ".join(f"{s.name} ({s.count} founders)" for s in exp.world.species_list)),
            ("brain", exp.spec.describe()), ("body", "morphology (29 genes)" if morph else (f"{len(exp.spec.body)} trait genes" if len(exp.spec.body) else "none")),
            ("mutation", str(exp.mutation)), ("seed", str(exp.seed))]
    secs.append("<section id='met'><div class='k'>Method</div><h2>Settings</h2><div class='method'>" + "".join(f"<div>{a}</div><div>{html.escape(b)}</div>" for a, b in meth) + "</div></section>")
    nav = [("sum", "Summary"), ("chg", "What changed"), ("time", "Timeline")] + ([("bod", "Bodies")] if morph else []) + [("lin", "Lineages")] + ([("study", "Replication")] if study is not None else []) + [("rep", "Replay"), ("met", "Method")]
    page = (f"<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>{html.escape(title)}</title><style>{CSS}</style></head><body>"
            f"<div class='wrap'><header><div class='k'>petrilab · lab report</div><h1>{html.escape(title)}</h1><p class='sub'>{html.escape(subtitle)}</p></header>"
            f"<nav><div class='in'>{''.join(f'<a href=#{i}>{n}</a>' for i, n in nav)}<button id='tg'>Light / dark</button></div></nav>"
            + "".join(secs) + "<footer>Generated by petrilab. Figures are drawn from this run's own records; nothing is loaded from the network.</footer></div>"
            f"<script>{JS}</script></body></html>")
    with open(path, "w", encoding="utf-8") as f:
        f.write(page)
    return path
