"""A tiny scene graph that renders to crisp SVG and to PNG (Pillow, supersampled), so diagrams look the same everywhere and need no external renderer.
Items: rounded rectangles, text, cubic paths with round caps and optional dashes, and polygons."""
from __future__ import annotations
import html, math
from . import fonts


def bez(p0, c1, c2, p1, n=24):
    out = []
    for i in range(n + 1):
        t = i / n; u = 1 - t
        out.append((u**3 * p0[0] + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t**3 * p1[0], u**3 * p0[1] + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t**3 * p1[1]))
    return out


class Scene:
    def __init__(self, w, h, design, background="canvas"):
        self.w, self.h, self.d, self.bg, self.items = float(w), float(h), design, design.c(background), []

    # primitives ---------------------------------------------------------------------------------------------------------------------------------------
    def rect(self, x, y, w, h, r, fill, opacity=1.0, cls="", data=None): self.items.append(("rect", x, y, w, h, min(r, w / 2, h / 2), fill, opacity, cls, data or {}))
    def text(self, x, y, s, size, weight=400, fill="#000", anchor="start", role="text", cls="", track=0.0): self.items.append(("text", x, y, s, size, weight, fill, anchor, role, cls, track))
    def path(self, segs, stroke, sw=2.0, dash=None, cls="", data=None): self.items.append(("path", segs, stroke, sw, dash, cls, data or {}))
    def poly(self, pts, fill, cls="", data=None): self.items.append(("poly", pts, fill, cls, data or {}))
    def group(self, name, cls="", data=None): self.items.append(("g", name, cls, data or {}))
    def end(self): self.items.append(("/g",))

    # SVG ----------------------------------------------------------------------------------------------------------------------------------------------
    def svg(self, embed_fonts=True, interactive=False, title="", desc="") -> str:
        d = self.d; f = lambda v: f"{v:.1f}".rstrip("0").rstrip(".")
        def attrs(cls, data): return (f' class="{cls}"' if cls else "") + "".join(f' data-{k}="{html.escape(str(v))}"' for k, v in data.items())
        o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {f(self.w)} {f(self.h)}" width="{f(self.w)}" height="{f(self.h)}" role="img" aria-label="{html.escape(title or "diagram")}">']
        if title: o.append(f"<title>{html.escape(title)}</title>")
        if desc: o.append(f"<desc>{html.escape(desc)}</desc>")
        if embed_fonts:
            seen, css = set(), []
            for it in self.items:
                if it[0] == "text":
                    fam = d.font(it[8]); w = it[5]
                    if (fam, w) not in seen and fonts.has(fam): seen.add((fam, w)); css.append(f"@font-face{{font-family:'{fam}';font-weight:{w};src:url(data:font/woff;base64,{fonts.woff_b64(fam, w)}) format('woff')}}")
            if css: o.append(f"<style>{''.join(css)}</style>")
        o.append(f'<rect width="{f(self.w)}" height="{f(self.h)}" fill="{self.bg}"/>')
        for it in self.items:
            k = it[0]
            if k == "rect": _, x, y, w, h, r, fill, op, cls, data = it; o.append(f'<rect x="{f(x)}" y="{f(y)}" width="{f(w)}" height="{f(h)}" rx="{f(r)}" fill="{fill}"' + (f' fill-opacity="{op}"' if op < 1 else "") + attrs(cls, data) + "/>")
            elif k == "text":
                _, x, y, s, size, wt, fill, anchor, role, cls, track = it; fam = d.font(role)
                o.append(f'<text x="{f(x)}" y="{f(y)}" font-family="\'{fam}\',system-ui,sans-serif" font-size="{f(size)}" font-weight="{wt}" fill="{fill}" text-anchor="{anchor}"' + (f' letter-spacing="{track * size:.2f}"' if track else "") + attrs(cls, {}) + f">{html.escape(s)}</text>")
            elif k == "path":
                _, segs, stroke, sw, dash, cls, data = it; p0 = segs[0]; dd = f"M{f(p0[0])} {f(p0[1])}" + "".join(f"C{f(a[0])} {f(a[1])} {f(b[0])} {f(b[1])} {f(c[0])} {f(c[1])}" for a, b, c in segs[1])
                o.append(f'<path d="{dd}" fill="none" stroke="{stroke}" stroke-width="{f(sw)}" stroke-linecap="round" stroke-linejoin="round"' + (f' stroke-dasharray="{dash}"' if dash else "") + attrs(cls, data) + "/>")
            elif k == "poly": _, pts, fill, cls, data = it; o.append(f'<polygon points="{" ".join(f(a) + "," + f(b) for a, b in pts)}" fill="{fill}" stroke="{fill}" stroke-width="1.5" stroke-linejoin="round"' + attrs(cls, data) + "/>")
            elif k == "g": o.append(f"<g" + attrs(it[2], it[3]) + ">")
            elif k == "/g": o.append("</g>")
        o.append("</svg>"); return "".join(o)

    # PNG ----------------------------------------------------------------------------------------------------------------------------------------------
    def png(self, path, scale=2, rounded=0):
        from PIL import Image, ImageDraw
        S = scale * 2; W, H = int(self.w * S), int(self.h * S); im = Image.new("RGB", (W, H), self.bg); dr = ImageDraw.Draw(im, "RGBA"); d = self.d
        def rgba(h, a=1.0): h = h.lstrip("#"); return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), int(255 * a))
        for it in self.items:
            k = it[0]
            if k == "rect": _, x, y, w, h, r, fill, op, *_ = it; dr.rounded_rectangle([x * S, y * S, (x + w) * S - 1, (y + h) * S - 1], radius=r * S, fill=rgba(fill, op))
            elif k == "poly": _, pts, fill, *_ = it; dr.polygon([(a * S, b * S) for a, b in pts], fill=rgba(fill)); dr.line([(a * S, b * S) for a, b in pts + [pts[0]]], fill=rgba(fill), width=int(1.5 * S), joint="curve")
            elif k == "path":
                _, segs, stroke, sw, dash, *_ = it; pts = [segs[0]]
                for a, b, c in segs[1]: pts += bez(pts[-1], a, b, c)[1:]
                if dash:
                    fine = [pts[0]]
                    for p, q in zip(pts, pts[1:]):
                        n_ = max(1, int(math.dist(p, q) / 1.5))
                        fine += [(p[0] + (q[0] - p[0]) * k / n_, p[1] + (q[1] - p[1]) * k / n_) for k in range(1, n_ + 1)]
                    pts = fine; on, off = [float(v) for v in dash.split(",")[:2]]; acc, draw, cur = 0.0, True, [pts[0]]
                    for p, q in zip(pts, pts[1:]):
                        seg = math.dist(p, q); acc += seg
                        if draw: cur.append(q)
                        lim = on if draw else off
                        if acc >= lim:
                            if draw and len(cur) > 1: self._stroke(dr, cur, S, sw, rgba(stroke))
                            draw, acc, cur = not draw, 0.0, [q]
                    if draw and len(cur) > 1: self._stroke(dr, cur, S, sw, rgba(stroke))
                else: self._stroke(dr, pts, S, sw, rgba(stroke))
            elif k == "text":
                _, x, y, s, size, wt, fill, anchor, role, cls, track = it; fnt = fonts.pil(d.font(role), wt, int(round(size * S))); a = {"start": "ls", "middle": "ms", "end": "rs"}[anchor]
                if track: self._tracked(dr, x * S, y * S, s, fnt, rgba(fill), a, track * size * S)
                else: dr.text((x * S, y * S), s, font=fnt, fill=rgba(fill), anchor=a)
        im = im.resize((int(self.w * scale), int(self.h * scale)), Image.LANCZOS)
        if rounded:
            m = Image.new("L", (im.width * 2, im.height * 2), 0); ImageDraw.Draw(m).rounded_rectangle([0, 0, im.width * 2 - 1, im.height * 2 - 1], radius=rounded * scale * 2, fill=255); m = m.resize(im.size, Image.LANCZOS)
            out = Image.new("RGBA", im.size, (0, 0, 0, 0)); out.paste(im, (0, 0), m); out.save(path)
        else: im.save(path)

    @staticmethod
    def _stroke(dr, pts, S, sw, col):
        w = max(1, int(sw * S)); P = [(a * S, b * S) for a, b in pts]; dr.line(P, fill=col, width=w, joint="curve"); r = w / 2
        for q in (P[0], P[-1]): dr.ellipse([q[0] - r, q[1] - r, q[0] + r, q[1] + r], fill=col)

    @staticmethod
    def _tracked(dr, x, y, s, fnt, col, anchor, track):
        total = sum(fnt.getlength(c) + track for c in s) - track; x0 = x - (total if anchor == "rs" else total / 2 if anchor == "ms" else 0)
        for c in s: dr.text((x0, y), c, font=fnt, fill=col, anchor="ls"); x0 += fnt.getlength(c) + track
