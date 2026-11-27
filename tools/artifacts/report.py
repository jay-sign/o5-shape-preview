"""Report tool: one call turns structured sections into a single self-contained HTML page (images and video embedded, light and dark themes,
print styles, auto table of contents) and lints it. The file opens anywhere with no server."""
from __future__ import annotations
import base64, html, json, mimetypes, re
from . import design as dz
from ._core import ToolCollection, Workspace, err, finite, parse_json

TYPES = {"heading", "text", "list", "image", "table", "metrics", "callout", "video", "interactive"}
MAX_EMBED = 24_000_000


def md(s: str) -> str:
    s = html.escape(s); s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s); s = re.sub(r"`(.+?)`", r"<code>\1</code>", s)
    return re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<em>\1</em>", s)


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "section"


CSS = """
*{box-sizing:border-box}html{scroll-behavior:smooth;-webkit-text-size-adjust:100%}
body{margin:0;background:var(--canvas);color:var(--ink);font:400 clamp(16px,1.05vw + 12px,19px)/1.62 var(--font-text);font-feature-settings:"kern","liga","calt";-webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility}
.wrap{max-width:760px;margin:0 auto;padding:clamp(40px,9vw,112px) 24px 128px}
header{margin-bottom:clamp(32px,6vw,64px)}
header h1{font:var(--w-display) clamp(2.1rem,5.2vw,3.6rem)/var(--lead-display) var(--font-display);letter-spacing:var(--track-display);margin:0 0 .35em;text-wrap:balance}
header p{color:var(--muted);margin:0;font-size:1.02rem}
nav{margin:0 0 clamp(32px,5vw,56px);padding:8px;background:var(--surface);border-radius:var(--r-lg);display:flex;flex-wrap:wrap;gap:4px}
nav a{color:var(--ink2);text-decoration:none;font-size:.88rem;font-weight:500;padding:.5em 1em;border-radius:var(--r-pill);transition:background .15s,color .15s}nav a:hover,nav a:focus-visible{background:var(--accent-soft);color:var(--ink);outline:none}
h2{font:var(--w-display) clamp(1.5rem,2.6vw,2rem)/1.2 var(--font-display);letter-spacing:var(--track-display);margin:2.4em 0 .6em;text-wrap:balance}
h3{font:600 1.1rem/1.3 var(--font-text);margin:1.8em 0 .4em}
p{margin:0 0 1.1em;max-width:68ch;text-wrap:pretty;color:var(--ink2)}ul{margin:0 0 1.2em;padding-left:1.2em;max-width:68ch;color:var(--ink2)}li{margin:.4em 0;padding-left:.2em}li::marker{color:var(--accent)}
strong{color:var(--ink);font-weight:600}code{font-family:var(--font-mono);background:var(--surface2);padding:.12em .45em;border-radius:var(--r-xs);font-size:.88em;color:var(--ink)}
figure{margin:2em 0;padding:clamp(8px,1.6vw,16px);background:var(--surface);border-radius:var(--r-lg)}figure img,figure video{width:100%;height:auto;display:block;border-radius:calc(var(--r-lg) - clamp(8px,1.6vw,16px))}
figcaption{color:var(--muted);font-size:.86rem;padding:.8em .6em .3em}
.table{overflow-x:auto;margin:2em 0;padding:10px 14px;background:var(--surface);border-radius:var(--r-lg)}
table{border-collapse:separate;border-spacing:0;width:100%;font-size:.94rem}th{text-align:left;color:var(--muted);font-weight:500;font-size:.82rem;padding:.8em 1em}
td{padding:.8em 1em;border-top:1px solid var(--line);color:var(--ink2)}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
tr.hl td{background:var(--accent-soft);color:var(--ink);font-weight:600;border-top-color:transparent}tr.hl td:first-child{border-radius:var(--r-pill) 0 0 var(--r-pill)}tr.hl td:last-child{border-radius:0 var(--r-pill) var(--r-pill) 0}
.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin:2em 0}.metrics.m4{grid-template-columns:repeat(2,1fr)}@media(max-width:520px){.metrics.m4{grid-template-columns:1fr}}.metric.long b{font-size:clamp(1.7rem,4vw,2.3rem);line-height:1.1}
.metric{background:var(--surface);border-radius:var(--r-lg);padding:clamp(20px,3vw,28px)}.metric:first-child{background:var(--accent);color:var(--on-accent)}
.metric b{display:block;font:var(--w-display) clamp(2.2rem,5vw,3.2rem)/1 var(--font-display);letter-spacing:var(--track-display);font-variant-numeric:tabular-nums}.metric span{display:block;font-size:.92rem;margin-top:.7em;color:var(--muted)}.metric:first-child span{color:inherit;opacity:.86}
.callout{background:var(--accent-soft);padding:clamp(18px,2.6vw,26px) clamp(20px,3vw,30px);border-radius:var(--r-lg);margin:2em 0;color:var(--ink)}.callout p{color:inherit;margin:0}
.callout.warn{background:color-mix(in srgb,var(--warn) 14%,var(--canvas))}.callout.good{background:color-mix(in srgb,var(--good) 14%,var(--canvas))}
@media (prefers-reduced-motion:reduce){html{scroll-behavior:auto}*{transition:none!important}}
@media print{body{background:#fff;color:#000}nav{display:none}.wrap{padding:0}figure,table,.metric{break-inside:avoid}}
"""


def build(root) -> ToolCollection:
    ws = root if isinstance(root, Workspace) else Workspace(root); tc = ToolCollection()

    @tc
    def build_report_html(path: str, title: str, sections_json: str, subtitle: str = "", theme: str = "fog", style_json: str = "", mode: str = "auto") -> dict:
        """Build a single self-contained HTML report from structured sections, with embedded images and video, a table of contents, dark mode and print
        styles. Returns lint problems (missing alt text, empty sections, unreadable tables) to fix before delivering.

        Args:
            path: Output .html path inside the workspace.
            title: Report title, a sentence that states the main finding.
            sections_json: JSON list of blocks. Each block has "type" and fields: heading {text, level 2 or 3}; text {text with **bold** and `code`};
                list {items: [strings]}; image {path, alt, caption}; table {header: [...], rows: [[...]], highlight_row: int, best: ["max"|"min"|""...]};
                metrics {items: [{value, label}]} (2 to 4; the first is the hero); callout {text, tone: "info"|"warn"|"good"}; video {path, caption}; interactive {path to an .html from make_interactive_chart or make_interactive_diagram, caption, height px}. SVG diagrams go in image blocks.
            subtitle: Optional line under the title, such as the date and the data source.
            theme: Built-in theme (fog, ink, moss, petal) or a saved custom theme. Its paired light or dark look is included, so the page follows the reader's system.
            style_json: Optional one-off token overrides, e.g. {"accent": "#E5484D", "font": "editorial", "radius_scale": 1.4}. See list_design_options.
            mode: auto (follow the reader's system), or force the theme's own look with "theme" or its paired look with "pair".
        """
        try: out = ws.out(path, ".html")
        except ValueError as e: return err("bad_path", str(e))
        blocks, e = parse_json(sections_json, "sections_json")
        if e: return e
        if not isinstance(blocks, list) or not blocks: return err("bad_sections", "sections_json must be a non-empty list of blocks")
        try: dsg = dz.resolve(ws, theme, style_json)
        except ValueError as e: return err("bad_option", str(e))
        if mode not in ("auto", "theme", "pair"): return err("bad_option", "mode is auto, theme or pair")
        if not title.strip(): return err("missing_text", "title is required")
        body, toc, problems, embedded, words = [], [], [], 0, 0
        for i, b in enumerate(blocks):
            if not isinstance(b, dict) or b.get("type") not in TYPES: return err("bad_block", f"block {i} needs a 'type' in {sorted(TYPES)}")
            t = b["type"]
            if t == "heading":
                lv = 3 if b.get("level") == 3 else 2; txt = str(b.get("text", "")).strip()
                if not txt: return err("bad_block", f"block {i}: heading needs text")
                sid = f"{slug(txt)}-{i}"; body.append(f'<h{lv} id="{sid}">{html.escape(txt)}</h{lv}>')
                if lv == 2: toc.append((sid, txt))
            elif t == "text":
                txt = str(b.get("text", "")).strip()
                if not txt: problems.append(f"block {i}: empty text"); continue
                words += len(txt.split()); body += [f"<p>{md(p)}</p>" for p in txt.split("\n\n")]
            elif t == "list":
                items = b.get("items")
                if not isinstance(items, list) or not items: return err("bad_block", f"block {i}: list needs items")
                words += sum(len(str(x).split()) for x in items); body.append("<ul>" + "".join(f"<li>{md(str(x))}</li>" for x in items) + "</ul>")
            elif t == "interactive":
                try: p = ws.existing(str(b.get("path", "")))
                except ValueError as ex: return err("bad_path", f"block {i}: {ex}")
                if not p.is_file() or p.suffix.lower() != ".html": return err("file_not_found", f"block {i}: interactive needs an existing .html file made by make_interactive_chart or make_interactive_diagram")
                src = p.read_text(encoding="utf-8"); embedded += len(src)
                if embedded > MAX_EMBED: return err("too_large", "embedded media exceeds 24 MB")
                cap = html.escape(str(b.get("caption", ""))); hgt = int(b.get("height", 520)) if str(b.get("height", 520)).isdigit() else 520
                body.append(f'<figure class="live"><iframe title="{cap or "interactive figure"}" sandbox="allow-scripts" loading="lazy" style="width:100%;height:{max(240, min(hgt, 1200))}px;border:0;border-radius:var(--r-lg);background:var(--surface)" srcdoc="{html.escape(src, quote=True)}"></iframe>' + (f"<figcaption>{cap}</figcaption>" if cap else "") + "</figure>")
                if not cap: problems.append(f"block {i}: interactive {p.name} has no caption")
            elif t in ("image", "video"):
                try: p = ws.existing(str(b.get("path", "")))
                except ValueError as ex: return err("bad_path", f"block {i}: {ex}")
                if not p.is_file(): return err("file_not_found", f"block {i}: {b.get('path')} does not exist")
                data = p.read_bytes(); embedded += len(data)
                if embedded > MAX_EMBED: return err("too_large", "embedded media exceeds 24 MB; downscale images or shorten the video")
                mime = mimetypes.guess_type(p.name)[0] or ("video/mp4" if t == "video" else "image/png"); uri = f"data:{mime};base64,{base64.b64encode(data).decode()}"; cap = html.escape(str(b.get("caption", "")))
                if t == "image":
                    if not str(b.get("alt", "")).strip(): problems.append(f"block {i}: image {p.name} has no alt text")
                    body.append(f'<figure><img src="{uri}" alt="{html.escape(str(b.get("alt", "")))}">' + (f"<figcaption>{cap}</figcaption>" if cap else "") + "</figure>")
                else:
                    body.append(f'<figure><video controls preload="metadata" src="{uri}"></video>' + (f"<figcaption>{cap}</figcaption>" if cap else "") + "</figure>")
                if not cap: problems.append(f"block {i}: {t} {p.name} has no caption")
            elif t == "table":
                h, rows = b.get("header"), b.get("rows")
                if not isinstance(h, list) or not isinstance(rows, list) or not rows or any(not isinstance(r, list) or len(r) != len(h) for r in rows): return err("bad_block", f"block {i}: table needs header and rectangular rows")
                num = [all(finite(r[j]) for r in rows) for j in range(len(h))]; hl = b.get("highlight_row", -1); best = b.get("best") or [""] * len(h); bi = {}
                for j, m in enumerate(best):
                    col = [(r[j], k) for k, r in enumerate(rows) if finite(r[j])]
                    if m in ("max", "min") and col: bi[j] = (max if m == "max" else min)(col)[1]
                def cell(v): return f"{v:.3g}" if finite(v) and not isinstance(v, int) else html.escape("" if v is None else str(v))
                trs = "".join(f'<tr class="{"hl" if k == hl else ""}">' + "".join(f'<td class="{"n" if num[j] else ""}">' + (f"<strong>{cell(v)}</strong>" if bi.get(j) == k else cell(v)) + "</td>" for j, v in enumerate(r)) + "</tr>" for k, r in enumerate(rows))
                body.append('<div class="table"><table><thead><tr>' + "".join(f'<th class="{"n" if num[j] else ""}">{html.escape(str(x))}</th>' for j, x in enumerate(h)) + f"</tr></thead><tbody>{trs}</tbody></table></div>")
            elif t == "metrics":
                it = b.get("items")
                if not isinstance(it, list) or not 2 <= len(it) <= 4 or any(not isinstance(x, dict) or "value" not in x or "label" not in x for x in it): return err("bad_block", f"block {i}: metrics needs 2 to 4 items with value and label")
                body.append(f'<div class="metrics m{len(it)}">' + "".join(f'<div class="metric{" long" if len(str(x["value"])) > 6 else ""}"><b>{html.escape(str(x["value"]))}</b><span>{html.escape(str(x["label"]))}</span></div>' for x in it) + "</div>")
            elif t == "callout":
                tone = b.get("tone", "info"); txt = str(b.get("text", "")).strip()
                if not txt: return err("bad_block", f"block {i}: callout needs text")
                body.append(f'<div class="callout {"warn" if tone == "warn" else "good" if tone == "good" else ""}"><p>{md(txt)}</p></div>'); words += len(txt.split())
        if not any(b["type"] == "heading" for b in blocks): problems.append("no headings: long reports need sections")
        if words > 6000: problems.append(f"{words} words is long; lead with the finding and move detail to an appendix")
        css = dsg.css(embed_fonts=True, with_dark_pair=True) + f":root{{--w-display:{dsg.pairing['display_weight']}}}" + CSS
        pair_mode = "dark" if dsg.mode == "light" else "light"
        if mode == "theme": attr = f' data-theme="{dsg.mode}"'
        elif mode == "pair": attr = f' data-theme="{pair_mode}"'
        else: attr = ""
        nav = ("<nav>" + "".join(f'<a href="#{s}">{html.escape(t)}</a>' for s, t in toc) + "</nav>") if len(toc) >= 3 else ""
        doc = (f'<!doctype html><html lang="en"{attr}><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark"><title>{html.escape(title)}</title>'
               f'<style>{css}</style></head><body><div class="wrap"><header><h1>{html.escape(title)}</h1>' + (f"<p>{html.escape(subtitle)}</p>" if subtitle else "") + f"</header>{nav}{''.join(body)}</div></body></html>")
        out.write_text(doc, encoding="utf-8")
        return dict(ok=True, path=ws.rel(out), size_kb=round(len(doc) / 1024), sections=len(toc), words=words, problems=problems)

    return tc
