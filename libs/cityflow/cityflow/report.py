"""Self-contained HTML comparison report (images embedded, no external assets)."""
from __future__ import annotations

import base64
import html
from pathlib import Path

import numpy as np

from .render import render_png

CSS = """
:root{color-scheme:light dark;--serif:"Source Serif 4","Iowan Old Style",Georgia,serif;--sans:"IBM Plex Sans",system-ui,-apple-system,"Segoe UI",sans-serif;--mono:"IBM Plex Mono",ui-monospace,"SF Mono",Menlo,monospace;
--bg:#f4f1e8;--panel:#fbf9f3;--line:#ddd7c7;--text:#1c1b18;--mute:#6e6a5e;--bad:#b4452a;--good:#3f7a5c}
@media (prefers-color-scheme:dark){:root{--bg:#111316;--panel:#181b1f;--line:#2a2e34;--text:#ebe8df;--mute:#a9a597;--bad:#e47a52;--good:#6fb391}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:15px/1.55 var(--sans)}
main{max-width:1100px;margin:0 auto;padding:48px 24px 80px}h1{font:600 clamp(28px,4vw,40px)/1.12 var(--serif);letter-spacing:-.01em;margin:0 0 8px}
h2{font:600 22px/1.2 var(--serif);margin:48px 0 14px;padding-top:18px;border-top:1px solid var(--line)}.sub{color:var(--mute);margin-bottom:30px;font:13px/1.6 var(--mono)}
table{border-collapse:collapse;width:100%;background:var(--panel);border:1px solid var(--line);border-radius:10px;overflow:hidden}
th,td{padding:10px 16px;text-align:right;border-bottom:1px solid var(--line);font-variant-numeric:tabular-nums}
th:first-child,td:first-child{text-align:left}th{color:var(--mute);font:500 11px var(--mono);letter-spacing:.08em;text-transform:uppercase}tr:last-child td{border:0}
.good{color:var(--good)}.bad{color:var(--bad)}.mute{color:var(--mute)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(480px,1fr));gap:16px}
figure{margin:0;background:var(--panel);border:1px solid var(--line);border-radius:10px;overflow:hidden}
figure img{width:100%;display:block}figcaption{padding:11px 16px;color:var(--mute);font:12px var(--mono)}
ul{padding-left:20px}li{margin:4px 0}
"""


def _img(png: bytes, caption: str) -> str:
    b = base64.b64encode(png).decode()
    return f'<figure><img alt="{html.escape(caption)}" src="data:image/png;base64,{b}"><figcaption>{html.escape(caption)}</figcaption></figure>'


def build_report(cmp, path, title: str | None = None, notes: str = "", size=(1100, 900)) -> Path:
    base = cmp.base
    title = title or f"{base.name}: scenario comparison"
    out = [f"<!doctype html><meta charset=utf-8><title>{html.escape(title)}</title><style>{CSS}</style><main>",
           f"<h1>{html.escape(title)}</h1><div class=sub>Baseline <b>{html.escape(base.scenario)}</b> vs "
           + ", ".join(f"<b>{html.escape(c.scenario)}</b>" for c in cmp.others)
           + f" · {cmp.kind} model · map data © OpenStreetMap contributors" + "</div>"]
    if notes:
        out.append(f"<p>{html.escape(notes)}</p>")
    out.append("<h2>What changed</h2>")
    for c in cmp.others:
        edits = c.edit_log[len(base.edit_log):]
        out.append(f"<p><b>{html.escape(c.scenario)}</b></p><ul>" + ("".join(
            f"<li>{html.escape(e['text'])}</li>" for e in edits) or "<li class=mute>No edits recorded</li>") + "</ul>")
    out.append("<h2>Metrics</h2><table><tr><th></th>" + "".join(
        f"<th>{html.escape(c.scenario)}</th>" for c in cmp.scenarios) + "</tr>")
    for r in cmp.table():
        cells = [f"<td>{r['values'][0]:,.1f}</td>"]
        for i in range(1, len(r["values"])):
            cls = "" if r["better"][i] is None else ("good" if r["better"][i] else "bad")
            p = r["pct"][i]
            ptxt = f" <span class=mute>({p:+.1f}%)</span>" if np.isfinite(p) and abs(p) > 0.05 else ""
            cells.append(f'<td class="{cls}">{r["values"][i]:,.1f}{ptxt}</td>')
        out.append(f"<tr><td>{html.escape(r['label'])} <span class=mute>{html.escape(r['unit'])}</span></td>{''.join(cells)}</tr>")
    out.append("</table><h2>Congestion maps</h2><div class=grid>")
    mode = "vc"
    for c in cmp.scenarios:
        res = c.results[cmp.kind]
        out.append(_img(render_png(c, None, mode, res, base, size, 110, bottlenecks=6), f"{c.scenario}: volume / capacity, bottlenecks circled"))
    out.append("</div>")
    for c in cmp.others:
        out.append(f"<h2>{html.escape(c.scenario)}: where traffic moved</h2><div class=grid>")
        out.append(_img(render_png(c, None, "delta", c.results[cmp.kind], base, size, 110,
                                   title=f"{c.scenario} vs {base.scenario}"), "Red: more traffic · blue: less traffic · gold: new roads"))
        ch = cmp.edge_changes(c, "flow", 8)
        rows = lambda L: "".join(f"<tr><td>{html.escape(x['name'])} <span class=mute>{x['road']}</span></td><td>{x['change']:+,.0f}</td></tr>" for x in L)
        out.append(f"<div><table><tr><th>Largest increases</th><th>veh/h</th></tr>{rows(ch['increase'])}</table><br>"
                   f"<table><tr><th>Largest decreases</th><th>veh/h</th></tr>{rows(ch['decrease'])}</table></div></div>")
    out.append("</main>")
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("".join(out), encoding="utf-8")
    return p
