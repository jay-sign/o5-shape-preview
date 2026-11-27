"""Deck tools: build a PowerPoint deck from structured slides on a real design system, with measured text fitting (never overflowing), pre-rounded pictures,
no shadows, tone instead of borders, and a free-form canvas slide so nothing is locked. build_deck lints the deck, renders every slide with LibreOffice using the
bundled fonts, and checks the pixels for spill.

State lives on disk as decks/<deck_id>.json, so every tool is stateless and a deck survives restarts."""
from __future__ import annotations
import hashlib, json, os, re, shutil, subprocess, tempfile
from pathlib import Path
from . import colorlab as cl, design as dz, fonts
from ._core import ToolCollection, ToolResponse, Workspace, err, finite, parse_json

SW, SH = 13.333, 7.5                    # inches, 16:9
MX = 0.9                                # side margin
TOP, BOT = 2.45, 6.7                    # content band
SLIDE_R = 2.1                           # slide corner radii are the 1920-canvas radii times this, so rounding reads at slide scale
LAYOUTS = ("cover", "statement", "section", "points", "metrics", "figure", "split", "compare", "table", "steps", "quote", "canvas")
MIN_BODY_PT = 16


# ---------------------------------------------------------------------------------------------------------------------------------------- text engine
def _len_pt(font, text, pt, tracking):
    return font.getlength(text) / 10 + tracking * pt * len(text)


def text_height(d, paras, width_in, pt, role="body", bold=False, gap=0.45, indent_in=0.0):
    """Height in inches of wrapped paragraphs. Greedy word wrap with real glyph widths of the bundled fonts, plus tracking, at the role's leading."""
    fam = d.font("display" if role in ("display", "title", "heading", "number") else "text"); trk = d.pairing["tracking"] if role in ("display", "title", "heading", "number") else 0.0
    lead = d.pairing["leading"] if role in ("display", "title", "heading", "number") else 1.36
    f = fonts.pil(fam, 700 if bold else 400, int(round(pt * 10))); maxw = (width_in - indent_in) * 72 * 0.985; lines = 0
    for p in paras:
        cur, n = "", 1
        for w in p.split():
            t = (cur + " " + w).strip()
            if _len_pt(f, t, pt, trk) <= maxw or not cur: cur = t
            else: n += 1; cur = w
        lines += n
    return lines * pt * lead / 72 + max(0, len(paras) - 1) * pt * gap / 72


def balanced(d, text, width_in, pt, role="title", bold=True):
    """Break a headline into the same number of lines the greedy wrap would use, but with the lines as even as possible, so no line ends on a lone word."""
    fam = d.font("display" if role in ("display", "title", "heading", "number") else "text"); trk = d.pairing["tracking"] if role in ("display", "title", "heading", "number") else 0.0
    f = fonts.pil(fam, 700 if bold else 400, int(round(pt * 10))); words = text.split(); maxw = width_in * 72 * 0.985; W = lambda a, b: _len_pt(f, " ".join(words[a:b]), pt, trk)
    n = 1; cur = ""
    for w in words:
        t = (cur + " " + w).strip()
        if _len_pt(f, t, pt, trk) <= maxw or not cur: cur = t
        else: n += 1; cur = w
    if n == 1 or len(words) < 3: return text
    best = None                                                                                  # choose n-1 break points minimising the widest line, with every line within maxw
    def rec(start, k, acc):
        nonlocal best
        if k == 1:
            if W(start, len(words)) <= maxw:
                cost = max(acc + [W(start, len(words))]); 
                if best is None or cost < best[0]: best = (cost, acc + [W(start, len(words))], None)
            return
    import itertools
    for cuts in itertools.combinations(range(1, len(words)), n - 1):
        idx = (0,) + cuts + (len(words),); widths = [W(idx[i], idx[i + 1]) for i in range(n)]
        if max(widths) <= maxw and (best is None or max(widths) < best[0] - 1e-6): best = (max(widths), idx, None)
    if best is None: return text
    idx = best[1]; return "\n".join(" ".join(words[idx[i]:idx[i + 1]]) for i in range(n))


def fit_pt(d, paras, width_in, height_in, max_pt, min_pt, role="body", bold=False, gap=0.45, indent_in=0.0):
    pt = max_pt
    while pt > min_pt and text_height(d, paras, width_in, pt, role, bold, gap, indent_in) > height_in: pt -= 1
    return pt, text_height(d, paras, width_in, pt, role, bold, gap, indent_in) <= height_in


def widest(d, texts, pt, role="body", bold=False):
    fam = d.font("display" if role in ("display", "title", "heading", "number") else "text"); trk = d.pairing["tracking"] if role in ("display", "title", "heading", "number") else 0.0
    f = fonts.pil(fam, 700 if bold else 400, int(round(pt * 10))); return max(_len_pt(f, t, pt, trk) for t in texts) / 72


def _rgb(h):
    from pptx.dml.color import RGBColor
    h = h.lstrip("#"); return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _strip_style(shape):
    """Remove the theme style reference so shapes have no inherited shadow, outline or glow: flat tone only."""
    from pptx.oxml.ns import qn
    st = shape._element.find(qn("p:style"))
    if st is not None: shape._element.remove(st)


def _tb(sl, d, x, y, w, h, paras, pt, color, role="body", bold=False, align="l", gap=0.45, anchor="t", indent_in=0.0):
    from pptx.util import Inches, Pt
    from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
    display = role in ("display", "title", "heading", "number"); fam = d.font("display" if display else "text"); trk = d.pairing["tracking"] if display else 0.0; lead = d.pairing["leading"] if display else 1.36
    box = sl.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)); tf = box.text_frame; tf.word_wrap = True; tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = {"t": MSO_ANCHOR.TOP, "m": MSO_ANCHOR.MIDDLE, "b": MSO_ANCHOR.BOTTOM}[anchor]
    for i, text in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph(); p.alignment = {"l": PP_ALIGN.LEFT, "c": PP_ALIGN.CENTER, "r": PP_ALIGN.RIGHT}[align]
        p.space_after = Pt(pt * gap) if i < len(paras) - 1 else Pt(0); p.line_spacing = Pt(round(pt * lead, 1))
        for li, part in enumerate(text.split("\n")):
            if li: p.add_line_break()
            r = p.add_run(); r.text = part; r.font.size = Pt(pt); r.font.bold = bool(bold); r.font.name = fam; r.font.color.rgb = _rgb(color)
            rPr = r._r.get_or_add_rPr()
            if trk: rPr.set("spc", str(int(round(trk * pt * 100))))
            for tag in ("a:ea", "a:cs"):                                                   # keep East Asian / complex-script fallbacks on the same face
                from pptx.oxml.ns import qn
                from lxml import etree
                e = etree.SubElement(rPr, qn(tag)); e.set("typeface", fam)
    return box


def _shape(sl, kind, x, y, w, h, fill, radius_in=None):
    """kind: rect, round (rounded rectangle with radius_in), pill, circle. Flat fill, no outline, no shadow."""
    from pptx.util import Inches
    from pptx.enum.shapes import MSO_SHAPE
    mso = {"rect": MSO_SHAPE.RECTANGLE, "round": MSO_SHAPE.ROUNDED_RECTANGLE, "pill": MSO_SHAPE.ROUNDED_RECTANGLE, "circle": MSO_SHAPE.OVAL}[kind]
    s = sl.shapes.add_shape(mso, Inches(x), Inches(y), Inches(w), Inches(h)); s.fill.solid(); s.fill.fore_color.rgb = _rgb(fill); s.line.fill.background(); _strip_style(s)
    if kind == "pill": s.adjustments[0] = 0.5
    elif kind == "round": s.adjustments[0] = max(0.0, min(0.5, (radius_in or 0.3) / max(min(w, h), 1e-6)))
    return s


def _rad(d, name, w, h):
    return min(d.r(name) / 1920 * SW * SLIDE_R, min(w, h) / 2)


def _card(sl, d, x, y, w, h, fill, radius="lg"):
    return _shape(sl, "round", x, y, w, h, fill, _rad(d, radius, w, h))


def _picture(sl, ws, assets, d, rel, alt, x, y, w, h, radius="xl", fit="contain"):
    """A picture composited into a rounded frame of exactly w x h inches (cover crops to fill; contain fits inside). Opaque images get rounded corners;
    images that already carry a transparent rounded card (charts made with card=True) are placed as they are. Returns the on-slide scale (shown / native)."""
    from PIL import Image, ImageDraw
    from pptx.util import Inches
    src = ws.existing(rel); im = Image.open(src); native_dpi = (im.info.get("dpi") or (0, 0))[0]; im = im.convert("RGBA"); iw, ih = im.size; dpi = 220
    has_alpha = im.getchannel("A").getextrema()[0] < 250; W, H = int(w * dpi), int(h * dpi)
    if fit == "cover": sc = max(W / iw, H / ih)
    else: sc = min(W / iw, H / ih)
    nw, nh = max(1, int(iw * sc)), max(1, int(ih * sc)); im = im.resize((nw, nh), Image.LANCZOS)
    if fit == "cover": left, top = (nw - W) // 2, (nh - H) // 2; im = im.crop((left, top, left + W, top + H)); nw, nh = W, H
    if not has_alpha:
        r = int(_rad(d, radius, nw / dpi, nh / dpi) * dpi); m = Image.new("L", (nw * 2, nh * 2), 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, nw * 2 - 1, nh * 2 - 1), radius=r * 2, fill=255); im.putalpha(m.resize((nw, nh), Image.LANCZOS))
    out = assets / f"{hashlib.md5((rel + str(w) + str(h) + fit + radius).encode()).hexdigest()[:12]}.png"; assets.mkdir(parents=True, exist_ok=True); im.save(out, dpi=(dpi, dpi))
    px, py = x + (w - nw / dpi) / 2, y + (h - nh / dpi) / 2; pic = sl.shapes.add_picture(str(out), Inches(px), Inches(py), Inches(nw / dpi), Inches(nh / dpi)); pic._element.nvPicPr.cNvPr.set("descr", alt or "")
    shown = (nw / dpi) / ((iw / native_dpi) if native_dpi >= 150 else 1e9) if native_dpi >= 150 else None
    return shown


def _footer(sl, d, deck_title, idx, total, fg):
    _tb(sl, d, MX, 6.98, 8, 0.3, [deck_title], 11, fg, role="small"); _tb(sl, d, SW - MX - 1.2, 6.98, 1.2, 0.3, [f"{idx} / {total}"], 11, fg, role="small", align="r")


def _title(sl, d, text, fg, y=0.75, h=1.4):
    """Headline at the top left, balanced across its lines. Returns the number of lines so the content can start the right distance below."""
    pt, ok = fit_pt(d, [text], SW - 2 * MX, h, 38, 26, role="title", bold=True); b = balanced(d, text, SW - 2 * MX, pt, "title", True)
    _tb(sl, d, MX, y, SW - 2 * MX, h, [b], pt, fg, role="title", bold=True)
    return pt, ok, b.count("\n") + 1


def _dot(sl, d, x, y, size, fill):
    return _shape(sl, "circle", x, y, size, size, fill)


# ----------------------------------------------------------------------------------------------------------------------------------------- layouts
def render_slide(prs, ws, assets, d, s, idx, total, deck_title):
    from pptx.util import Inches, Pt
    sl = prs.slides.add_slide(prs.slide_layouts[6]); L = s["layout"]; info = dict(index=idx, layout=L, min_pt=None, nofit=[], image_scale=None)
    canvas, surface, ink, ink2, muted, acc, soft, on_acc = (d.c(k) for k in ("canvas", "surface", "ink", "ink2", "muted", "accent", "accent_soft", "on_accent"))
    bg = acc if L == "section" else (d.c(s["background"]) if (L == "canvas" and s.get("background")) else canvas); sl.background.fill.solid(); sl.background.fill.fore_color.rgb = _rgb(bg)
    on = lambda pt: info.__setitem__("min_pt", pt if info["min_pt"] is None else min(info["min_pt"], pt))
    def fit(*a, **k):
        pt, ok = fit_pt(d, *a, **k); on(pt)
        if not ok: info["nofit"].append(a[0][0][:40] if a[0] else "")
        return pt
    fg = on_acc if L == "section" else ink; fg2 = cl.mix(acc, on_acc, 0.25) if L == "section" else muted

    if L == "cover":
        wL = SW - 2 * MX - (6.3 if s.get("cover_style", "shapes") == "shapes" else 1.5); pt = fit([s["title"]], wL, 3.2, 64, 38, role="display", bold=True)
        th = text_height(d, [s["title"]], wL, pt, "display", True); y0 = 3.55 - th / 2 - (0.2 if s.get("subtitle") else 0)
        _tb(sl, d, MX, y0, wL, th + 0.1, [balanced(d, s["title"], wL, pt, "display", True)], pt, ink, role="display", bold=True)
        if s.get("subtitle"):
            sp = fit([s["subtitle"]], wL, 1.0, 22, 16, role="body"); _tb(sl, d, MX, y0 + th + 0.35, wL, 1.0, [s["subtitle"]], sp, muted, role="body")
        if s.get("author"): _tb(sl, d, MX, 6.55, 8, 0.35, [s["author"]], 14, ink2, role="small")
        if s.get("cover_style", "shapes") == "shapes":                                      # the one memorable moment: three rounded forms from the theme, quiet and balanced
            _shape(sl, "circle", 7.95, 0.8, 4.9, 4.9, acc); _shape(sl, "pill", 7.45, 4.55, 5.4, 1.5, ink); _shape(sl, "circle", 11.35, 5.3, 1.25, 1.25, soft if d.mode == "light" else cl.mix(canvas, acc, 0.5))
    elif L == "statement":
        wL = SW - 2 * MX - 1.2; pt = fit([s["text"]], wL, 3.6, 54, 30, role="display", bold=True); th = text_height(d, [s["text"]], wL, pt, "display", True)
        y0 = 3.3 - th / 2 - (0.35 if s.get("support") else 0); _tb(sl, d, MX, y0, wL, th + 0.1, [balanced(d, s["text"], wL, pt, "display", True)], pt, ink, role="display", bold=True)
        if s.get("support"): sp = fit([s["support"]], wL - 1.5, 1.2, 24, 16, role="body"); _tb(sl, d, MX, y0 + th + 0.55, wL - 1.5, 1.2, [s["support"]], sp, muted, role="body")
        _footer(sl, d, deck_title, idx, total, muted)
    elif L == "section":
        wL = SW - 2 * MX - 2.5; pt = fit([s["title"]], wL, 2.6, 60, 34, role="display", bold=True); th = text_height(d, [s["title"]], wL, pt, "display", True); y0 = 3.5 - th / 2
        _tb(sl, d, MX, y0, wL, th + 0.1, [balanced(d, s["title"], wL, pt, "display", True)], pt, on_acc, role="display", bold=True)
        if s.get("subtitle"): sp = fit([s["subtitle"]], wL, 1.0, 24, 16, role="body"); _tb(sl, d, MX, y0 + th + 0.3, wL, 1.0, [s["subtitle"]], sp, on_acc, role="body")
        _footer(sl, d, deck_title, idx, total, on_acc)
    elif L == "quote":
        wL = SW - 2 * MX - 1.4; pt = fit([s["quote"]], wL, 3.4, 46, 26, role="display", bold=False); th = text_height(d, [s["quote"]], wL, pt, "display", False); qy = 3.4 - th / 2
        _shape(sl, "pill", MX, qy, 0.12, th, acc); _tb(sl, d, MX + 0.55, qy, wL, th + 0.1, [balanced(d, s["quote"], wL, pt, "display", False)], pt, ink, role="display")
        if s.get("attribution"): _tb(sl, d, MX + 0.55, qy + th + 0.35, wL, 0.5, [s["attribution"]], 18, muted, role="small")
        _footer(sl, d, deck_title, idx, total, muted)
    elif L == "canvas":
        render_canvas(sl, ws, assets, d, s, info, on, bg)
        if s.get("footer", True): _footer(sl, d, deck_title, idx, total, muted)
    else:
        _tp, _tok, _nl = _title(sl, d, s["title"], ink); on(26)
        TOP_ = 1.95 if _nl == 1 else 2.45; H = BOT - TOP_
        if L == "points":
            items = s["bullets"]; img = s.get("image"); wide = False
            if img:
                from PIL import Image
                iw, ih = Image.open(ws.existing(img)).size; wide = iw / ih >= 1.6
            few = len(items) <= 4
            if img and wide:
                w_ = SW - 2 * MX - 0.5; bh = min(3.0, text_height(d, items, w_, 22, "body", gap=0.8, indent_in=0.5) + 0.1); pt = fit(items, w_, bh, 22, 18, gap=0.8, indent_in=0.5); y = TOP_ - 0.1
                for t in items: th = text_height(d, [t], w_, pt, "body", indent_in=0.5); _dot(sl, d, MX, y + pt * 1.36 / 72 / 2 - 0.07, 0.14, acc); _tb(sl, d, MX + 0.5, y, w_, th, [t], pt, ink, indent_in=0.5); y += th + 0.28
                info["image_scale"] = _picture(sl, ws, assets, d, img, s.get("alt", ""), MX, max(y + 0.1, TOP_ + 1.1), SW - 2 * MX, BOT - max(y + 0.1, TOP_ + 1.1))
            else:
                w_ = (5.6 if img else SW - 2 * MX - 1.0); pt = fit(items, w_, H, 32 if len(items) <= 3 and not img else 28 if few else 24, MIN_BODY_PT, gap=0.9, indent_in=0.5)
                hs = [text_height(d, [t], w_, pt, "body", indent_in=0.5) for t in items]; gap = 0.34 if few else 0.24; y = TOP_
                for t, th in zip(items, hs): _dot(sl, d, MX, y + pt * 1.36 / 72 / 2 - 0.08, 0.16, acc); _tb(sl, d, MX + 0.5, y, w_, th + 0.05, [t], pt, ink, indent_in=0.5); y += th + gap
                if img: info["image_scale"] = _picture(sl, ws, assets, d, img, s.get("alt", ""), MX + w_ + 0.9, TOP_ - 0.1, SW - 2 * MX - w_ - 0.9, H + 0.1)
        elif L == "figure":
            cap = s.get("caption", ""); ch = 0.5 if cap else 0.0; info["image_scale"] = _picture(sl, ws, assets, d, s["image"], s.get("alt", ""), MX, TOP_ - 0.15, SW - 2 * MX, H - ch + 0.15, fit=s.get("fit", "contain"))
            if cap: cp = fit([cap], SW - 2 * MX, 0.4, 15, 12, role="small"); _tb(sl, d, MX, BOT - 0.28, SW - 2 * MX, 0.4, [cap], cp, muted, role="small")
        elif L == "split":
            left = s.get("image_side", "right") == "right"; tw = 5.1; iw_ = SW - 2 * MX - tw - 0.9; tx = MX if left else MX + iw_ + 0.9; ix = MX + tw + 0.9 if left else MX
            paras = s["body"]; pt = fit(paras, tw, H, 26, MIN_BODY_PT, gap=0.8); _tb(sl, d, tx, TOP_, tw, H, paras, pt, ink2 if len(paras) > 1 else ink, gap=0.8)
            info["image_scale"] = _picture(sl, ws, assets, d, s["image"], s.get("alt", ""), ix, TOP_ - 0.1, iw_, H + 0.1, fit=s.get("fit", "cover"))
        elif L == "metrics":
            it = s["metrics"]; n = len(it); gap = 0.3; y0, hh = TOP_ - 0.1, H + 0.1
            def metric(m, x, y, w, h, hero, big):
                fill = acc if hero else surface; vf = on_acc if hero else ink; lf = on_acc if hero else ink2; _card(sl, d, x, y, w, h, fill, "xl" if hero else "lg"); pad = 0.5 if hero else 0.4
                if big:
                    vp = fit([str(m["value"])], w - 2 * pad, 1.9 if hero else 1.3, 104 if hero else 64, 36, role="number", bold=True); vh = text_height(d, [str(m["value"])], w - 2 * pad, vp, "number", True)
                    _tb(sl, d, x + pad, y + pad, w - 2 * pad, vh + 0.05, [str(m["value"])], vp, vf, role="number", bold=True)
                    lp = fit([m["label"]], w - 2 * pad, 1.0, 26 if hero else 20, 14); _tb(sl, d, x + pad, y + h - pad - 0.9, w - 2 * pad, 0.9, [m["label"]], lp, lf, anchor="b")
                    if m.get("note"): np_ = fit([m["note"]], w - 2 * pad, 0.5, 15, 11, role="small"); _tb(sl, d, x + pad, y + pad + vh + 0.1, w - 2 * pad, 0.5, [m["note"]], np_, lf if hero else muted, role="small")
                else:                                                                       # supporting row: value left, label right
                    vp = 52
                    while vp > 28 and (widest(d, [str(m["value"])], vp, "number", True) + 0.2 > w * 0.46 or vp * 1.04 / 72 > h - 0.3): vp -= 2
                    vw = widest(d, [str(m["value"])], vp, "number", True) + 0.25; on(vp)
                    _tb(sl, d, x + pad, y, vw, h, [str(m["value"])], vp, vf, role="number", bold=True, anchor="m"); lw = w - 2 * pad - vw - 0.3
                    lp = fit([m["label"] + ("  " + m["note"] if m.get("note") else "")], lw, h - 0.3, 20, 13); _tb(sl, d, x + pad + vw + 0.3, y, lw, h, [m["label"] + ("  " + m["note"] if m.get("note") else "")], lp, lf, anchor="m")
            if n == 2: w1 = (SW - 2 * MX - gap) * 0.58; metric(it[0], MX, y0, w1, hh, True, True); metric(it[1], MX + w1 + gap, y0, SW - 2 * MX - w1 - gap, hh, False, True)
            else:
                w1 = (SW - 2 * MX - gap) * 0.5; metric(it[0], MX, y0, w1, hh, True, True); rest = it[1:]; rh = (hh - gap * (len(rest) - 1)) / len(rest)
                for k, m in enumerate(rest): metric(m, MX + w1 + gap, y0 + k * (rh + gap), SW - 2 * MX - w1 - gap, rh, False, len(rest) == 1)
        elif L == "compare":
            gap = 0.3; cw = (SW - 2 * MX - gap) / 2; sides = (s["left"], s["right"]); pad = 0.5
            need = max(text_height(d, sd["bullets"], cw - 2 * pad, 22, "body", gap=0.8, indent_in=0.45) for sd in sides); chh = float(min(H + 0.1, max(3.6, need + 1.9))); y0 = TOP_ - 0.1 + (H + 0.1 - chh) / 2
            for k, side in enumerate(sides):
                x = MX + k * (cw + gap); _card(sl, d, x, y0, cw, chh, soft if k else surface, "xl"); hp = fit([side["title"]], cw - 2 * pad, 0.7, 28, 20, role="heading", bold=True)
                _tb(sl, d, x + pad, y0 + pad - 0.05, cw - 2 * pad, 0.7, [side["title"]], hp, ink, role="heading", bold=True)
                pt = fit(side["bullets"], cw - 2 * pad, chh - 1.5 - pad + 0.3, 22, MIN_BODY_PT, gap=0.8, indent_in=0.45); y = y0 + pad + 0.95
                for t in side["bullets"]:
                    th = text_height(d, [t], cw - 2 * pad, pt, "body", indent_in=0.45); _dot(sl, d, x + pad, y + pt * 1.36 / 72 / 2 - 0.06, 0.12, acc if k else muted); _tb(sl, d, x + pad + 0.45, y, cw - 2 * pad - 0.45, th + 0.05, [t], pt, ink, indent_in=0.45); y += th + 0.22
        elif L == "steps":
            st = s["steps"]; n = len(st); cw = (SW - 2 * MX) / n; cy = TOP_ + 0.6; dia = 0.95
            _shape(sl, "pill", MX + dia / 2, cy + dia / 2 - 0.025, SW - 2 * MX - dia, 0.05, d.c("line"))
            for k, step in enumerate(st):
                x = MX + k * cw; _shape(sl, "circle", x, cy, dia, dia, acc); _tb(sl, d, x, cy, dia, dia, [str(k + 1)], 30, on_acc, role="number", bold=True, align="c", anchor="m")
                tp = fit([step["title"]], cw - 0.4, 1.0, 24, 18, role="heading", bold=True); _tb(sl, d, x, cy + dia + 0.4, cw - 0.4, 1.0, [step["title"]], tp, ink, role="heading", bold=True)
                if step.get("text"):
                    th_ = text_height(d, [step["title"]], cw - 0.4, tp, "heading", True); bp = fit([step["text"]], cw - 0.4, BOT - (cy + dia + 0.4 + th_ + 0.2), 18, 14); _tb(sl, d, x, cy + dia + 0.4 + th_ + 0.2, cw - 0.4, BOT - (cy + dia + 0.6 + th_), [step["text"]], bp, ink2)
        elif L == "table":
            hd, rows = s["header"], s["rows"]; nr = len(rows) + 1; nc = len(hd); pad = 0.45; cardh = min(H + 0.1, 2 * pad + 0.7 + 0.62 * len(rows) - 0.05); y0 = TOP_ - 0.1
            _card(sl, d, MX, y0, SW - 2 * MX, cardh, surface, "xl"); rh = 0.62; hh = 0.7; num = [all(finite(r[j]) for r in rows) for j in range(nc)]
            best = {}
            for j, m in enumerate(s.get("best") or []):
                col = [(r[j], i) for i, r in enumerate(rows) if finite(r[j])]
                if m in ("max", "min") and col: best[j] = (max if m == "max" else min)(col)[1]
            hl = s.get("highlight_row", -1)
            if hl >= 0: _shape(sl, "pill", MX + 0.2, y0 + pad + hh - 0.05 + rh * hl - 0.02 + 0.0, SW - 2 * MX - 0.4, rh + 0.0, soft)
            cells = [[(f"{v:.3g}" if finite(v) and not isinstance(v, int) else str(v)) for v in r] for r in rows]; tw = SW - 2 * MX - 2 * pad - 0.2
            cwid = [max([widest(d, [hd[j]], 15)] + [widest(d, [c[j]], 20, bold=True) for c in cells]) + 0.3 for j in range(nc)]; scale = tw / sum(cwid); cwid = [c * scale for c in cwid]; xs = [MX + pad + 0.1]
            for j in range(nc - 1): xs.append(xs[-1] + cwid[j])
            on(15)
            for j in range(nc): _tb(sl, d, xs[j], y0 + pad, cwid[j] - 0.15, 0.4, [hd[j]], 15, muted, align="r" if num[j] else "l")
            for i, row in enumerate(cells):
                yy = y0 + pad + hh - 0.05 + rh * i
                for j, c in enumerate(row):
                    isb = best.get(j) == i; col = acc if isb and cl.contrast(acc, surface) >= 4.5 else ink
                    _tb(sl, d, xs[j], yy, cwid[j] - 0.15, rh, [c], 20, col, bold=isb or i == hl, align="r" if num[j] else "l", anchor="m")
                if i < len(cells) - 1 and i != hl and i + 1 != hl: _shape(sl, "rect", MX + pad + 0.1, yy + rh, SW - 2 * MX - 2 * pad - 0.2, 0.012, d.c("line"))
            on(20)
        if s.get("notes") or True: _footer(sl, d, deck_title, idx, total, muted)
    if s.get("notes"): sl.notes_slide.notes_text_frame.text = s["notes"]
    return info


def render_canvas(sl, ws, assets, d, s, info, on, bg):
    """Free-form slide. Elements (inches on a 13.333 x 7.5 slide; colours are theme tokens or #hex):
      text   {x,y,w,h,text,role: display|title|heading|body|small|caption,color,align,bold,size(pt, optional: otherwise fitted),anchor}
      shape  {x,y,w,h,shape: rect|round|pill|circle,fill,radius: xs|sm|md|lg|xl}
      image  {x,y,w,h,path,alt,radius,fit: contain|cover}
      line   {x1,y1,x2,y2,color,weight_pt}"""
    from pptx.util import Inches, Pt
    from pptx.enum.shapes import MSO_CONNECTOR
    ROLE = {"display": (60, 34, True), "title": (38, 24, True), "heading": (26, 18, True), "body": (22, 14, False), "small": (16, 12, False), "caption": (13, 11, False)}
    for el in s.get("elements", []):
        t = el["type"]
        if t == "shape": _shape(sl, el.get("shape", "rect"), el["x"], el["y"], el["w"], el["h"], d.c(el.get("fill", "surface")), _rad(d, el.get("radius", "lg"), el["w"], el["h"]))
        elif t == "image": r = _picture(sl, ws, assets, d, el["path"], el.get("alt", ""), el["x"], el["y"], el["w"], el["h"], el.get("radius", "xl"), el.get("fit", "contain")); info["image_scale"] = r if info["image_scale"] is None else info["image_scale"]
        elif t == "line":
            ln = sl.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(el["x1"]), Inches(el["y1"]), Inches(el["x2"]), Inches(el["y2"])); ln.line.color.rgb = _rgb(d.c(el.get("color", "line"))); ln.line.width = Pt(el.get("weight_pt", 1.5)); _strip_style(ln)
        elif t == "text":
            role = el.get("role", "body"); mx, mn, bd = ROLE[role]; paras = el["text"] if isinstance(el["text"], list) else [el["text"]]; bold = el.get("bold", bd)
            if el.get("size"): pt = float(el["size"]); ok = text_height(d, paras, el["w"], pt, role, bold) <= el["h"] + 0.02
            else: pt, ok = fit_pt(d, paras, el["w"], el["h"], mx, mn, role=role, bold=bold)
            on(pt)
            if not ok: info["nofit"].append(str(paras[0])[:40])
            _tb(sl, d, el["x"], el["y"], el["w"], el["h"], paras, pt, d.c(el.get("color", "ink")), role=role, bold=bold, align=el.get("align", "l"), anchor=el.get("anchor", "t"))


# ------------------------------------------------------------------------------------------------------------------------------------------- lint
def _rect(el): return (el["x"], el["y"], el["x"] + el["w"], el["y"] + el["h"])


def _overlap(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0]); h = min(a[3], b[3]) - max(a[1], b[1]); return max(w, 0) * max(h, 0)


def lint_spec(ws, d, spec) -> list[dict]:
    """Quality rules that apply before anything is rendered. severity: error (fix before delivering), warn (should fix), info."""
    P = []; add = lambda sev, i, msg: P.append(dict(severity=sev, slide=i, message=msg)); seen = {}; any_notes = False; sizes = []
    for i, s in enumerate(spec["slides"], 1):
        L = s["layout"]; t = s.get("title", "") or ""; words = len(t.split()); any_notes |= bool(s.get("notes"))
        if L in ("points", "metrics", "figure", "split", "compare", "table", "steps"):
            if words > 16: add("warn", i, f"title has {words} words; a headline should fit in two lines (about 12 words)")
            if words < 3: add("warn", i, "title is a topic label; write the takeaway as a sentence (for example 'Optimised design cuts cost by 26%')")
            if t.strip().lower() in seen: add("warn", i, f"title duplicates slide {seen[t.strip().lower()]}")
            seen[t.strip().lower()] = i
            if t.isupper() and words > 1: add("warn", i, "all-caps title: use sentence case")
        if L == "points":
            b = s["bullets"]
            if len(b) > 6: add("error", i, f"{len(b)} points; keep to 6 or fewer, or split the slide")
            for x in b:
                if len(x.split()) > 22: add("warn", i, f"point has {len(x.split())} words: '{x[:40]}...'; keep under 22")
            if sum(len(x.split()) for x in b) > 90: add("warn", i, "more than 90 words on one slide; a slide is not a document")
        if L == "steps" and not 3 <= len(s["steps"]) <= 5: add("error", i, "steps needs 3 to 5 steps")
        if L == "split" and sum(len(x.split()) for x in s["body"]) > 70: add("warn", i, "more than 70 words beside a picture; cut it down")
        if s.get("image") or L == "canvas":
            for rel, alt in ([(s["image"], s.get("alt", ""))] if s.get("image") else []) + [(e["path"], e.get("alt", "")) for e in s.get("elements", []) if e["type"] == "image"]:
                try:
                    if not ws.existing(rel).is_file(): add("error", i, f"image not found: {rel}")
                except ValueError: add("error", i, "image path leaves the workspace")
                if not str(alt).strip(): add("warn", i, "image has no alt text")
        if L == "table" and (len(s["rows"]) > 8 or len(s["header"]) > 6): add("warn", i, "table larger than 8 rows or 6 columns will be hard to read; show the top rows or use a table image")
        if L == "metrics" and any(len(str(m["value"])) > 9 for m in s["metrics"]): add("info", i, "very long metric value; shorten it (for example 4.2k instead of 4,213 simulations)")
        if L == "canvas":
            els = s.get("elements", []); texts = [e for e in els if e["type"] == "text"]; bgc = d.c(s.get("background") or "canvas")
            for e in els:
                if e["type"] in ("line",): continue
                x0, y0, x1, y1 = _rect(e)
                if x0 < -0.01 or y0 < -0.01 or x1 > SW + 0.01 or y1 > SH + 0.01:
                    if not e.get("bleed"): add("warn", i, f"{e['type']} runs off the slide; set \"bleed\": true if intentional")
                elif e["type"] == "text" and (x0 < 0.5 or x1 > SW - 0.5 or y0 < 0.4 or y1 > SH - 0.3): add("warn", i, "text sits inside the safe margin (0.5 in sides, 0.4 in top and bottom)")
            for a, b in itertools_combinations(texts):
                if _overlap(_rect(a), _rect(b)) > 0.04: add("warn", i, f"text boxes overlap: '{str(a['text'])[:24]}' and '{str(b['text'])[:24]}'")
            for e in texts:
                size = e.get("size")
                if size and size < 12: add("warn", i, f"text at {size} pt is too small to read on a slide")
                under = [sh for sh in els if sh["type"] == "shape" and _overlap(_rect(sh), _rect(e)) > 0.5 * e["w"] * e["h"]]; back = d.c(under[-1].get("fill", "surface")) if under else bgc
                try: r = cl.contrast(d.c(e.get("color", "ink")), back)
                except KeyError as ex: add("error", i, str(ex)); continue
                if r < 4.5 and (e.get("size") or 22) < 24: add("warn", i, f"low contrast {r:.1f}:1 for '{str(e['text'])[:24]}'; text needs 4.5:1")
    n = len(spec["slides"])
    if n > 20: add("info", 0, f"{n} slides; consider whether every slide earns its place")
    if n >= 4 and not any_notes: add("info", 0, "no speaker notes on any slide")
    if n and spec["slides"][0]["layout"] != "cover": add("warn", 1, "first slide is not a cover")
    return P


def itertools_combinations(xs):
    import itertools
    return itertools.combinations(xs, 2)


# ----------------------------------------------------------------------------------------------------------------------------------------- preview
def render_preview(pptx: Path, outdir: Path, dpi=60, timeout=180):
    """pptx -> pdf (LibreOffice, with the bundled fonts installed) -> one png per slide (pdftoppm). Raises RuntimeError with the reason."""
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice or not shutil.which("pdftoppm"): raise RuntimeError("renderer_unavailable: needs LibreOffice (soffice) and pdftoppm")
    outdir.mkdir(parents=True, exist_ok=True)
    try:
        from tools.scratch import scratch as _scratch
        _ctx = _scratch("deck_preview_")
    except Exception:
        _ctx = tempfile.TemporaryDirectory()
    with _ctx as td:
        td = str(td)
        fonts.install_for_render(Path(td)); env = dict(os.environ, HOME=td, XDG_CONFIG_HOME=td + "/.config", XDG_CACHE_HOME=td + "/.cache")
        r = subprocess.run([soffice, f"-env:UserInstallation=file://{td}/lo", "--headless", "--convert-to", "pdf", "--outdir", td, str(pptx)], capture_output=True, text=True, timeout=timeout, env=env)
        pdf = Path(td) / (pptx.stem + ".pdf")
        if not pdf.exists(): raise RuntimeError("conversion failed: " + (r.stderr or r.stdout)[-200:])
        subprocess.run(["pdftoppm", "-r", str(dpi), "-png", str(pdf), str(outdir / "slide")], check=True, timeout=timeout)
    return sorted(outdir.glob("slide-*.png"))


def margin_check(png: Path) -> list[str]:
    """Content that reaches the outer edge band means text or a picture spilled off its box (the footer is allowed inside the bottom band)."""
    import numpy as np
    from PIL import Image
    a = np.asarray(Image.open(png).convert("RGB"), dtype=np.float32); H, W = a.shape[:2]; bgc = np.median(np.concatenate([a[:3].reshape(-1, 3), a[-3:].reshape(-1, 3), a[:, :3].reshape(-1, 3), a[:, -3:].reshape(-1, 3)]), axis=0)
    ink = np.abs(a - bgc).max(axis=2) > 40; bx, by = int(0.02 * W), int(0.012 * H); out = []
    if ink[:by].any(): out.append("content reaches the top edge")
    if ink[:, :bx].any(): out.append("content reaches the left edge")
    if ink[:, -bx:].any(): out.append("content reaches the right edge")
    if ink[-by:].any(): out.append("content reaches the bottom edge")
    return out


# --------------------------------------------------------------------------------------------------------------------------------------- tools
def build(root) -> ToolCollection:
    ws = root if isinstance(root, Workspace) else Workspace(root); tc = ToolCollection()

    def path_of(deck_id):
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,48}", deck_id or ""): raise ValueError("deck_id must be lowercase letters, digits, - or _ (max 49 chars)")
        ddir = ws.safe("decks"); ddir.mkdir(parents=True, exist_ok=True)
        return ddir / f"{deck_id}.json"

    def load(deck_id):
        p = path_of(deck_id)
        if not p.exists(): return None, err("unknown_deck", f"no deck '{deck_id}'; call create_deck first")
        return json.loads(p.read_text()), None

    def save(deck_id, spec): path_of(deck_id).write_text(json.dumps(spec, indent=1))

    def add(deck_id, slide, position):
        try: spec, e = load(deck_id)
        except ValueError as ex: return err("bad_deck_id", str(ex))
        if e: return e
        n = len(spec["slides"]); pos = n if position < 0 else position
        if pos > n: return err("bad_position", f"position must be between 0 and {n}")
        if n >= 40: return err("too_many_slides", "a deck is limited to 40 slides")
        spec["slides"].insert(pos, slide); save(deck_id, spec); return dict(ok=True, deck_id=deck_id, slide_number=pos + 1, slides=len(spec["slides"]))

    def need(text, name, maxlen):
        if not isinstance(text, str) or not text.strip(): return err("missing_text", f"{name} is required")
        if len(text) > maxlen: return err("too_long", f"{name} is {len(text)} characters; the limit is {maxlen}")

    def img_ok(image_path, alt_text):
        try:
            if not ws.existing(image_path).is_file(): return err("file_not_found", image_path)
        except ValueError as ex: return err("bad_path", str(ex))
        if not str(alt_text).strip(): return err("missing_alt", "alt_text is required when an image is used")

    def strs(x, lo, hi, name):
        if not isinstance(x, list) or not lo <= len(x) <= hi or not all(isinstance(i, str) and i.strip() for i in x): return err("bad_" + name, f"{name} must be {lo} to {hi} non-empty strings")

    @tc
    def create_deck(deck_id: str, title: str, subtitle: str = "", author: str = "", theme: str = "fog", style_json: str = "", cover_style: str = "shapes") -> dict:
        """Start a new deck on disk with a cover slide. Add slides with the add_*_slide tools, then call build_deck.

        Args:
            deck_id: Short id such as o5-results (lowercase letters, digits, - and _).
            title: Deck title, ideally the main finding as a sentence.
            subtitle: Optional line under the title, such as what was tested and when.
            author: Optional name shown on the cover.
            theme: Built-in theme (fog, ink, moss, petal) or a saved custom theme name. See list_design_options.
            style_json: Optional JSON of token overrides for the whole deck, such as {"accent": "#F26B21", "font": "editorial", "radius_scale": 1.4}.
            cover_style: shapes (three rounded forms drawn from the theme) or plain (type only).
        """
        try: p = path_of(deck_id); dz.resolve(ws, theme, style_json)
        except ValueError as ex: return err("bad_input", str(ex))
        if cover_style not in ("shapes", "plain"): return err("bad_option", "cover_style is shapes or plain")
        bad = need(title, "title", 160)
        if bad: return bad
        if p.exists(): return err("deck_exists", f"deck '{deck_id}' already exists; use another id or remove_slide to edit it")
        save(deck_id, dict(title=title.strip(), theme=theme, style_json=style_json, slides=[dict(layout="cover", title=title.strip(), subtitle=subtitle, author=author, cover_style=cover_style)]))
        return dict(ok=True, deck_id=deck_id, slides=1)

    @tc
    def add_bullets_slide(deck_id: str, title: str, bullets_json: str, image_path: str = "", alt_text: str = "", notes: str = "", position: int = -1) -> dict:
        """Add a slide with a headline and up to 6 short points, optionally with a chart or picture (made with card=True, size 'half') beside them.
        A wide picture is stacked under the points instead. Points get round markers; text is fitted to the space.

        Args:
            deck_id: Deck id from create_deck.
            title: The takeaway as a sentence of at most 12 words.
            bullets_json: JSON list of 1 to 6 strings, each under 22 words.
            image_path: Optional image inside the workspace.
            alt_text: Describes the image for screen readers; required when image_path is set.
            notes: Optional speaker notes.
            position: Zero-based insert position; -1 appends.
        """
        b, e = parse_json(bullets_json, "bullets_json")
        if e: return e
        bad = need(title, "title", 160) or strs(b, 1, 6, "bullets")
        if bad: return bad
        if image_path:
            bad = img_ok(image_path, alt_text)
            if bad: return bad
        return add(deck_id, dict(layout="points", title=title.strip(), bullets=[x.strip() for x in b], image=image_path, alt=alt_text, notes=notes), position)

    @tc
    def add_image_slide(deck_id: str, title: str, image_path: str, alt_text: str, caption: str = "", fit: str = "contain", notes: str = "", position: int = -1) -> dict:
        """Add a slide that shows one chart, picture or contact sheet as large as possible in a rounded frame under a headline.

        Args:
            deck_id: Deck id from create_deck.
            title: The takeaway as a sentence.
            image_path: Image inside the workspace.
            alt_text: Describes the image for screen readers.
            caption: Optional one-line caption or source under the picture.
            fit: contain (whole image visible) or cover (fill the frame and crop, for photos).
            notes: Optional speaker notes.
            position: Zero-based insert position; -1 appends.
        """
        bad = need(title, "title", 160) or img_ok(image_path, alt_text)
        if bad: return bad
        if fit not in ("contain", "cover"): return err("bad_option", "fit is contain or cover")
        return add(deck_id, dict(layout="figure", title=title.strip(), image=image_path, alt=alt_text, caption=caption, fit=fit, notes=notes), position)

    @tc
    def add_split_slide(deck_id: str, title: str, body_json: str, image_path: str, alt_text: str, image_side: str = "right", fit: str = "cover", notes: str = "", position: int = -1) -> dict:
        """Add a slide with a short explanation on one side and a picture or chart in a rounded frame on the other.

        Args:
            deck_id: Deck id from create_deck.
            title: The takeaway as a sentence.
            body_json: JSON list of 1 to 3 short paragraphs (under 70 words in total).
            image_path: Image inside the workspace.
            alt_text: Describes the image for screen readers.
            image_side: right or left.
            fit: cover (fill and crop, for photos) or contain (whole image, for charts).
            notes: Optional speaker notes.
            position: Zero-based insert position; -1 appends.
        """
        b, e = parse_json(body_json, "body_json")
        if e: return e
        bad = need(title, "title", 160) or strs(b, 1, 3, "body") or img_ok(image_path, alt_text)
        if bad: return bad
        if image_side not in ("left", "right") or fit not in ("cover", "contain"): return err("bad_option", "image_side is left or right; fit is cover or contain")
        return add(deck_id, dict(layout="split", title=title.strip(), body=[x.strip() for x in b], image=image_path, alt=alt_text, image_side=image_side, fit=fit, notes=notes), position)

    @tc
    def add_metrics_slide(deck_id: str, title: str, metrics_json: str, notes: str = "", position: int = -1) -> dict:
        """Add a slide of 2 to 4 headline numbers. The first is the hero, set large on an accent card; the rest sit quietly beside it, so the eye knows
        where to land. Put the number that matters most first.

        Args:
            deck_id: Deck id from create_deck.
            title: The takeaway as a sentence.
            metrics_json: JSON list of 2 to 4 objects {"value": "71%", "label": "success on fresh seeds", "note": "30 seeds"}. value is short text (at most 12 characters).
            notes: Optional speaker notes.
            position: Zero-based insert position; -1 appends.
        """
        m, e = parse_json(metrics_json, "metrics_json")
        if e: return e
        bad = need(title, "title", 160)
        if bad: return bad
        if not isinstance(m, list) or not 2 <= len(m) <= 4 or any(not isinstance(x, dict) or not str(x.get("value", "")).strip() or not str(x.get("label", "")).strip() for x in m): return err("bad_metrics", "give 2 to 4 objects, each with value and label")
        if any(len(str(x["value"])) > 12 for x in m): return err("value_too_long", "metric values must be at most 12 characters (for example 4.2k, 71%, 0.80 s)")
        return add(deck_id, dict(layout="metrics", title=title.strip(), metrics=[dict(value=str(x["value"]), label=str(x["label"]), note=str(x.get("note", ""))) for x in m], notes=notes), position)

    @tc
    def add_table_slide(deck_id: str, title: str, header_json: str, rows_json: str, highlight_row: int = -1, best_json: str = "", notes: str = "", position: int = -1) -> dict:
        """Add a slide with a clean table on a rounded surface (at most 8 rows and 6 columns): numbers right-aligned, hairline separators, the recommended row
        picked out with a soft pill, and the best value per column in the accent colour.

        Args:
            deck_id: Deck id from create_deck.
            title: The takeaway as a sentence.
            header_json: JSON list of column names.
            rows_json: JSON list of rows, each a list with one cell per column.
            highlight_row: Zero-based row to emphasise, such as the recommended design. -1 for none.
            best_json: Optional JSON list with one entry per column: "max", "min" or "".
            notes: Optional speaker notes.
            position: Zero-based insert position; -1 appends.
        """
        h, e = parse_json(header_json, "header_json")
        if e: return e
        r, e = parse_json(rows_json, "rows_json")
        if e: return e
        bad = need(title, "title", 160)
        if bad: return bad
        if not isinstance(h, list) or not 1 <= len(h) <= 6 or not isinstance(r, list) or not 1 <= len(r) <= 8 or any(not isinstance(x, list) or len(x) != len(h) for x in r): return err("bad_table", "need 1-6 columns, 1-8 rows, one cell per column in every row")
        if highlight_row >= len(r): return err("bad_highlight", "highlight_row is beyond the last row")
        best = []
        if best_json:
            best, e = parse_json(best_json, "best_json")
            if e: return e
            if len(best) != len(h): return err("bad_best", "best_json needs one entry per column")
        return add(deck_id, dict(layout="table", title=title.strip(), header=[str(x) for x in h], rows=r, highlight_row=highlight_row, best=best, notes=notes), position)

    @tc
    def add_compare_slide(deck_id: str, title: str, left_title: str, left_bullets_json: str, right_title: str, right_bullets_json: str, notes: str = "", position: int = -1) -> dict:
        """Add a two-panel comparison, for example baseline versus optimised, or what worked versus what failed. The right panel is tinted with the accent,
        so it reads as the one to remember.

        Args:
            deck_id: Deck id from create_deck.
            title: The takeaway as a sentence.
            left_title: Heading of the left panel.
            left_bullets_json: JSON list of 1 to 5 strings for the left panel.
            right_title: Heading of the right panel.
            right_bullets_json: JSON list of 1 to 5 strings for the right panel.
            notes: Optional speaker notes.
            position: Zero-based insert position; -1 appends.
        """
        lb, e = parse_json(left_bullets_json, "left_bullets_json")
        if e: return e
        rb, e = parse_json(right_bullets_json, "right_bullets_json")
        if e: return e
        bad = need(title, "title", 160) or need(left_title, "left_title", 60) or need(right_title, "right_title", 60) or strs(lb, 1, 5, "bullets") or strs(rb, 1, 5, "bullets")
        if bad: return bad
        return add(deck_id, dict(layout="compare", title=title.strip(), left=dict(title=left_title, bullets=lb), right=dict(title=right_title, bullets=rb), notes=notes), position)

    @tc
    def add_steps_slide(deck_id: str, title: str, steps_json: str, notes: str = "", position: int = -1) -> dict:
        """Add a slide that shows a sequence of 3 to 5 steps along a line, for a process, pipeline or timeline. Use it only when order matters.

        Args:
            deck_id: Deck id from create_deck.
            title: The takeaway as a sentence.
            steps_json: JSON list of 3 to 5 objects {"title": "Plan", "text": "One sentence on what happens"}.
            notes: Optional speaker notes.
            position: Zero-based insert position; -1 appends.
        """
        st, e = parse_json(steps_json, "steps_json")
        if e: return e
        bad = need(title, "title", 160)
        if bad: return bad
        if not isinstance(st, list) or not 3 <= len(st) <= 5 or any(not isinstance(x, dict) or not str(x.get("title", "")).strip() for x in st): return err("bad_steps", "give 3 to 5 steps, each with a title")
        return add(deck_id, dict(layout="steps", title=title.strip(), steps=[dict(title=str(x["title"]), text=str(x.get("text", ""))) for x in st], notes=notes), position)

    @tc
    def add_statement_slide(deck_id: str, text: str, support: str = "", notes: str = "", position: int = -1) -> dict:
        """Add a slide that carries one big sentence, for the conclusion or the point everything else builds toward.

        Args:
            deck_id: Deck id from create_deck.
            text: The statement, at most 160 characters.
            support: Optional one-sentence follow-up in smaller type.
            notes: Optional speaker notes.
            position: Zero-based insert position; -1 appends.
        """
        bad = need(text, "text", 160)
        if bad: return bad
        return add(deck_id, dict(layout="statement", title=text[:60], text=text.strip(), support=support, notes=notes), position)

    @tc
    def add_section_slide(deck_id: str, title: str, subtitle: str = "", position: int = -1) -> dict:
        """Add a divider slide on a full accent background that opens a new part of the deck and gives the deck rhythm.

        Args:
            deck_id: Deck id from create_deck.
            title: Section name.
            subtitle: Optional one-line description.
            position: Zero-based insert position; -1 appends.
        """
        bad = need(title, "title", 100)
        if bad: return bad
        return add(deck_id, dict(layout="section", title=title.strip(), subtitle=subtitle), position)

    @tc
    def add_quote_slide(deck_id: str, quote: str, attribution: str = "", notes: str = "", position: int = -1) -> dict:
        """Add a single large quotation with a rounded accent bar, such as a user's words or a design principle.

        Args:
            deck_id: Deck id from create_deck.
            quote: The words, at most 220 characters.
            attribution: Optional source.
            notes: Optional speaker notes.
            position: Zero-based insert position; -1 appends.
        """
        bad = need(quote, "quote", 220)
        if bad: return bad
        return add(deck_id, dict(layout="quote", title=quote[:60], quote=quote.strip(), attribution=attribution, notes=notes), position)

    @tc
    def add_custom_slide(deck_id: str, elements_json: str, background: str = "canvas", title: str = "", footer: bool = True, notes: str = "", position: int = -1) -> dict:
        """Design a slide freely when no preset fits. You place text, shapes, pictures and lines in inches on a 13.333 x 7.5 slide; text is still measured and
        fitted to its box, pictures are rounded, colours are theme tokens (canvas, surface, surface2, ink, ink2, muted, line, accent, accent-soft, on-accent, good,
        warn, bad) or any #hex, and the linter still checks bounds, overlaps, contrast and size.
        Elements: {"type":"text","x":0.9,"y":1,"w":6,"h":2,"text":"...","role":"display|title|heading|body|small|caption","color":"ink","align":"l|c|r","anchor":"t|m|b"};
        {"type":"shape","shape":"rect|round|pill|circle","x":..,"y":..,"w":..,"h":..,"fill":"accent","radius":"xs|sm|md|lg|xl"};
        {"type":"image","path":"charts/a.png","alt":"...","x":..,"y":..,"w":..,"h":..,"fit":"contain|cover","radius":"xl"};
        {"type":"line","x1":..,"y1":..,"x2":..,"y2":..,"color":"line","weight_pt":1.5}. Elements are drawn in order. Nest corners: inner radius = outer radius minus padding.

        Args:
            deck_id: Deck id from create_deck.
            elements_json: JSON list of elements as described above (1 to 40).
            background: A colour token or #hex for the slide background.
            title: Optional name for the slide, used in the outline.
            footer: Draw the small deck title and page number.
            notes: Optional speaker notes.
            position: Zero-based insert position; -1 appends.
        """
        els, e = parse_json(elements_json, "elements_json")
        if e: return e
        try: spec, e2 = load(deck_id)
        except ValueError as ex: return err("bad_deck_id", str(ex))
        if e2: return e2
        try: d = dz.resolve(ws, spec["theme"], spec.get("style_json", "")); d.c(background)
        except (ValueError, KeyError) as ex: return err("bad_style", str(ex))
        if not isinstance(els, list) or not 1 <= len(els) <= 40: return err("bad_elements", "give 1 to 40 elements")
        need_keys = dict(text=("x", "y", "w", "h", "text"), shape=("x", "y", "w", "h"), image=("x", "y", "w", "h", "path"), line=("x1", "y1", "x2", "y2"))
        for i, el in enumerate(els):
            if not isinstance(el, dict) or el.get("type") not in need_keys: return err("bad_element", f"element {i} needs a type in {sorted(need_keys)}")
            miss = [k for k in need_keys[el["type"]] if k not in el]
            if miss: return err("bad_element", f"element {i} ({el['type']}) is missing {miss}")
            if any(not finite(el[k]) for k in need_keys[el["type"]] if k not in ("text", "path")): return err("bad_element", f"element {i}: coordinates must be numbers")
            if el["type"] in ("text", "shape", "image") and (el["w"] <= 0 or el["h"] <= 0): return err("bad_element", f"element {i}: w and h must be positive")
            if el["type"] == "text" and el.get("role", "body") not in ("display", "title", "heading", "body", "small", "caption"): return err("bad_element", f"element {i}: role must be display, title, heading, body, small or caption")
            if el["type"] == "shape" and el.get("shape", "rect") not in ("rect", "round", "pill", "circle"): return err("bad_element", f"element {i}: shape must be rect, round, pill or circle")
            try:
                for k in ("color", "fill"):
                    if k in el: d.c(el[k])
                if el["type"] == "image" and not ws.existing(el["path"]).is_file(): return err("file_not_found", el["path"])
            except (KeyError, ValueError) as ex: return err("bad_element", f"element {i}: {ex}")
        return add(deck_id, dict(layout="canvas", title=title or "Custom slide", elements=els, background=background, footer=footer, notes=notes), position)

    @tc
    def remove_slide(deck_id: str, slide_number: int) -> dict:
        """Delete one slide from a deck (numbering starts at 1). The cover slide cannot be removed.

        Args:
            deck_id: Deck id from create_deck.
            slide_number: Slide to remove, starting at 1.
        """
        try: spec, e = load(deck_id)
        except ValueError as ex: return err("bad_deck_id", str(ex))
        if e: return e
        if not 2 <= slide_number <= len(spec["slides"]): return err("bad_slide", f"slide_number must be 2 to {len(spec['slides'])}")
        spec["slides"].pop(slide_number - 1); save(deck_id, spec); return dict(ok=True, slides=len(spec["slides"]))

    @tc
    def get_deck_outline(deck_id: str) -> dict:
        """List the slides of a deck (number, layout, title) and the lint problems found so far, without building anything.

        Args:
            deck_id: Deck id from create_deck.
        """
        try: spec, e = load(deck_id)
        except ValueError as ex: return err("bad_deck_id", str(ex))
        if e: return e
        d = dz.resolve(ws, spec["theme"], spec.get("style_json", ""))
        return dict(ok=True, title=spec["title"], theme=spec["theme"], slides=[dict(n=i + 1, layout=s["layout"], title=(s.get("title") or "")[:90]) for i, s in enumerate(spec["slides"])], problems=lint_spec(ws, d, spec))

    @tc
    def build_deck(deck_id: str, path: str, preview: bool = True) -> ToolResponse:
        """Build the .pptx, lint it, and (by default) render every slide to an image to check the real result. Returns the lint problems, any slide whose text
        does not fit or whose content spills past the edges, the smallest font used on each slide, and a contact sheet of the whole deck to look at.
        Fix every error and warning, rebuild, and look at the sheet before delivering.

        Args:
            deck_id: Deck id from create_deck.
            path: Output .pptx path inside the workspace.
            preview: Render slides with LibreOffice and attach a contact sheet. Takes a few seconds; turn off only for quick drafts.
        """
        from pptx import Presentation
        try: spec, e = load(deck_id); out = ws.out(path, ".pptx")
        except ValueError as ex: return err("bad_input", str(ex))
        if e: return e
        try: d = dz.resolve(ws, spec["theme"], spec.get("style_json", ""))
        except ValueError as ex: return err("bad_style", str(ex))
        prs = Presentation(); prs.slide_width, prs.slide_height = int(SW * 914400), int(SH * 914400); n = len(spec["slides"]); fit = []; assets = ws.safe(f"decks/{deck_id}_assets")
        try:
            for i, s in enumerate(spec["slides"], 1): fit.append(render_slide(prs, ws, assets, d, s, i, n, spec["title"]))
        except Exception as ex: return err("build_failed", f"{type(ex).__name__}: {str(ex)[:240]}")
        prs.core_properties.title = spec["title"]; prs.save(str(out)); problems = lint_spec(ws, d, spec)
        for f in fit:
            for t in f["nofit"]: problems.append(dict(severity="error", slide=f["index"], message=f"text does not fit its box even at the smallest size: '{t}...'; cut words or split the slide"))
            if f["min_pt"] is not None and f["layout"] in ("points", "compare", "split") and f["min_pt"] < MIN_BODY_PT: problems.append(dict(severity="warn", slide=f["index"], message=f"text shrank to {f['min_pt']} pt to fit; cut words or split the slide"))
            if f.get("image_scale") and f["image_scale"] < 0.75: problems.append(dict(severity="warn", slide=f["index"], message=f"the chart is shown at {f['image_scale']:.0%} of its native size, so its text will be small; remake it with size='half' and card=True for beside-text use, or give it a slide of its own"))
        res = dict(ok=True, path=ws.rel(out), slides=n, problems=problems, overflow={}, min_font_pt={f["index"]: f["min_pt"] for f in fit if f["min_pt"]}); files = []
        if preview:
            pdir = ws.safe(f"decks/{deck_id}_preview")
            if pdir.exists(): shutil.rmtree(pdir)
            try:
                pngs = render_preview(out, pdir); spill = {}
                for k, png in enumerate(pngs, 1):
                    m = margin_check(png)
                    if m and spec["slides"][k - 1]["layout"] not in ("cover", "section") and not any(e_.get("bleed") for e_ in spec["slides"][k - 1].get("elements", [])): spill[k] = m
                res["overflow"] = spill
                for k, m in spill.items(): res["problems"].append(dict(severity="error", slide=k, message="rendered slide has " + "; ".join(m) + ": content overflows its box"))
                from PIL import Image, ImageDraw
                ims = [Image.open(p).convert("RGB") for p in pngs]; tw = 640; thh = int(ims[0].height * tw / ims[0].width); cols = 3 if len(ims) > 4 else 2; rows = (len(ims) + cols - 1) // cols
                sheet = Image.new("RGB", (cols * (tw + 10) + 10, rows * (thh + 10) + 10), (44, 48, 56)); dr = ImageDraw.Draw(sheet)
                for k, im in enumerate(ims): x = 10 + (k % cols) * (tw + 10); y = 10 + (k // cols) * (thh + 10); sheet.paste(im.resize((tw, thh)), (x, y)); dr.text((x + 8, y + 6), str(k + 1), fill=(255, 90, 90))
                sp = ws.safe(f"decks/{deck_id}_sheet.png"); sheet.save(sp); res["preview_sheet"] = ws.rel(sp); files.append(str(sp))
            except Exception as ex: res["preview_error"] = str(ex)[:240]
        res["errors"] = sum(p["severity"] == "error" for p in res["problems"])
        return ToolResponse(output=res, files=files)

    return tc
