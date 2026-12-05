"""Film renderer for the origin-of-life demo (Pillow + numpy + scipy; no GPU, no Blender needed).

Design language: a scientific plate, not a game. Warm paper ground, flat colour, hairline outlines, serif headlines,
generous space. No glow, bloom, grain or particles. Colour carries meaning and only three hues are used:

    teal   germ cell (divides)          ochre  soma cell (swims, never divides)          terracotta  grazer

Acts: title -> I. chemistry (autocatalytic network) -> II. evolution (time-lapse) -> III. close-up -> findings.
Deterministic given the recorded simulation; frames render in parallel and are encoded with H.264.
"""
from __future__ import annotations

import math
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from multiprocessing import get_context
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, map_coordinates

from .origin import ChemistryNetwork, OriginParams, _vent_x

# --------------------------------------------------------------------------- palette
PAPER = (246, 243, 236)
INK = (31, 41, 55)
MUTED = (112, 118, 128)
RULE = (214, 208, 196)
GROUND = (60, 66, 76)
WASH = (238, 214, 172)               # warm nutrient wash
GERM, GERM_FILL = (52, 115, 134), (178, 211, 220)
SOMA, SOMA_FILL = (176, 122, 22), (244, 214, 142)
GRAZER, GRAZER_FILL = (150, 56, 36), (201, 92, 64)
EDGE_FAINT = (218, 212, 200)
NODE_FAINT = (188, 184, 174)

_G: dict = {}


def _font(size: int, weight: int = 500, family: str = "Figtree"):
    try:
        from tools.artifacts import fonts
        p = fonts.path(family, weight)
        if p:
            return ImageFont.truetype(str(p), size)
    except Exception:
        pass
    for fb in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arial.ttf",
    ):
        if Path(fb).exists():
            return ImageFont.truetype(fb, size)
    return ImageFont.load_default()


def _ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def _fade(i, n, fin=18, fout=18):
    a = _ease(i / max(fin, 1)) if i < fin else 1.0
    if i > n - fout:
        a = min(a, _ease((n - i) / max(fout, 1)))
    return a


def _mix(c1, c2, t):
    return tuple(int(round(a + (b - a) * t)) for a, b in zip(c1, c2))


def _rgba(c, a):
    return (c[0], c[1], c[2], int(max(0, min(1, a)) * 255))


@dataclass
class Segment:
    kind: str
    n: int


class Cinematic:
    def __init__(self, sim: dict, raf: dict | None = None, stats: dict | None = None, size=(1920, 1080), ss: int = 2, fps: int = 30,
                 chem_seconds: float = 7.0, zoom_seconds: float = 8.0, title: str = "Origin", subtitle: str = "From chemistry to cells to bodies"):
        self.sim, self.raf, self.stats = sim, raf or {}, stats or {}
        self.W, self.H = size
        self.ss, self.fps = ss, fps
        self.P = OriginParams(**sim["params"])
        self.frames = sim["frames"]
        self.hist = sim["history"]
        self.title, self.subtitle = title, subtitle
        n_zoom = min(int(zoom_seconds * fps), max(1, len(self.frames) // 4))
        self.segments = [Segment("title", int(2.5 * fps)), Segment("chem", int(chem_seconds * fps)),
                         Segment("bio", len(self.frames)), Segment("zoom", n_zoom), Segment("end", int(4 * fps))]
        self.total = sum(s.n for s in self.segments)
        self.base_scale = self.W / self.P.width
        self.net = ChemistryNetwork()
        self.u = np.random.default_rng(7).random((self.net.n_mol, self.net.n_rx), dtype=np.float32)
        self.p_crit = float(self.stats.get("p_critical") or 1.0e-3)
        self._raf_cache: dict[int, tuple] = {}
        self._prepare_zoom_track()

    # ------------------------------------------------------------------ close-up camera track
    def _prepare_zoom_track(self):
        fr = self.frames
        n_zoom = self.segments[3].n
        self.zoom_first = len(fr) - n_zoom
        track, prev = [], None
        for k in range(self.zoom_first, len(fr)):
            f = fr[k]
            lab = f["label"]
            if len(lab) == 0:
                track.append(prev or (self.P.width / 2, self.P.height / 2, 1.0)); continue
            ncomp = lab.max() + 1
            gs = np.bincount(lab, minlength=ncomp)
            cx = np.bincount(lab, weights=f["x"], minlength=ncomp) / np.maximum(gs, 1)
            cy = np.bincount(lab, weights=f["y"], minlength=ncomp) / np.maximum(gs, 1)
            soma = np.bincount(lab, weights=(f["z"] > 0.5).astype(float), minlength=ncomp)
            if prev is None:
                ok = (gs >= 10) & (soma >= 2) & (soma < gs) & (cx > 9) & (cx < self.P.width - 9) & (cy > 7) & (cy < self.P.height - 7)
                score = np.where(ok, -np.abs(gs - 38) + 2.0 * np.minimum(soma, 6), -1e9)
                if score.max() < -1e8:
                    score = np.where(gs >= 4, -np.abs(gs - 38), -1e9)
                j = int(np.argmax(score))
            else:
                cand = np.flatnonzero(gs >= 4)
                if len(cand) == 0:
                    track.append(prev); continue
                j = int(cand[np.argmin(np.hypot(cx[cand] - prev[0], cy[cand] - prev[1]) - 0.05 * gs[cand])])
            prev = (float(cx[j]), float(cy[j]), float(gs[j]))
            track.append(prev)
        arr = np.array(track)
        if len(arr) > 6:
            arr = np.c_[gaussian_filter(arr[:, 0], 6, mode="nearest"), gaussian_filter(arr[:, 1], 6, mode="nearest"),
                        gaussian_filter(arr[:, 2], 12, mode="nearest")]
        self.zoom_track = arr

    # ------------------------------------------------------------------ timeline
    def locate(self, i: int):
        for s in self.segments:
            if i < s.n:
                return s.kind, i, s.n
            i -= s.n
        return "end", self.segments[-1].n - 1, self.segments[-1].n

    def frame(self, i: int) -> Image.Image:
        kind, k, n = self.locate(i)
        return {"title": self._title, "chem": self._chem, "bio": self._bio, "zoom": self._zoom, "end": self._end}[kind](k, n)

    # ------------------------------------------------------------------ text helpers
    def _overlay(self):
        return Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))

    def _comp(self, img, lay):
        return Image.alpha_composite(img.convert("RGBA"), lay).convert("RGB")

    def _tracked(self, d, xy, text, font, fill, tracking=3.0):
        x, y = xy
        for ch in text:
            d.text((x, y), ch, font=font, fill=fill)
            x += d.textlength(ch, font=font) + tracking
        return x

    def _wrap(self, d, text, font, width):
        lines, line = [], ""
        for w in text.split():
            trial = (line + " " + w).strip()
            if d.textlength(trial, font=font) > width and line:
                lines.append(line); line = w
            else:
                line = trial
        if line:
            lines.append(line)
        return lines

    def _caption(self, img, kicker, headline, body, a):
        """Documentary-style annotation, top-left."""
        if a <= 0.01:
            return img
        W, H = self.W, self.H
        lay = self._overlay(); d = ImageDraw.Draw(lay)
        x0, y = int(W * 0.06), int(H * 0.085)
        fk, fh, fb = _font(int(H * 0.017), 600), _font(int(H * 0.05), 600, "Fraunces"), _font(int(H * 0.0235), 400)
        self._tracked(d, (x0, y), kicker.upper(), fk, _rgba(GRAZER, a), tracking=H * 0.0035)
        y += int(H * 0.04)
        for ln in self._wrap(d, headline, fh, W * 0.40):
            d.text((x0, y), ln, font=fh, fill=_rgba(INK, a)); y += int(H * 0.058)
        y += int(H * 0.016)
        for ln in self._wrap(d, body, fb, W * 0.34):
            d.text((x0, y), ln, font=fb, fill=_rgba(MUTED, a)); y += int(H * 0.034)
        return self._comp(img, lay)

    def _legend(self, img, a=1.0):
        W, H = self.W, self.H
        lay = self._overlay(); d = ImageDraw.Draw(lay)
        f = _font(int(H * 0.0215), 500)
        fn = _font(int(H * 0.0215), 600)
        items = (("Germ cell", "divides", GERM_FILL, GERM), ("Soma cell", "swims, never divides", SOMA_FILL, SOMA),
                 ("Grazer", "eats small groups", GRAZER_FILL, GRAZER))
        x0, y0 = int(W * 0.76), int(H * 0.085)
        for j, (name, note, fill, edge) in enumerate(items):
            yy = y0 + j * int(H * 0.045)
            r = H * 0.0095
            d.ellipse([x0, yy + 4, x0 + 2 * r, yy + 4 + 2 * r], fill=_rgba(fill, a), outline=_rgba(edge, a), width=max(2, int(H * 0.0025)))
            d.text((x0 + 2 * r + 16, yy), name, font=fn, fill=_rgba(INK, a))
            d.text((x0 + 2 * r + 16 + d.textlength(name + "   ", font=fn), yy), note, font=f, fill=_rgba(MUTED, a))
        return self._comp(img, lay)

    # ------------------------------------------------------------------ world rendering
    def _wash(self, R, S, cx, cy):
        """Warm nutrient wash sampled in world coordinates, so it follows the camera."""
        W, H = self.W, self.H
        step = 8
        xs = (np.arange(0, W, step) - W / 2) / S + cx
        ys = cy - (np.arange(0, H, step) - H / 2) / S
        gx, gy = np.meshgrid(xs, ys)
        samp = map_coordinates(R, [gy - 0.5, gx - 0.5], order=1, mode="constant", cval=0.0)
        samp = gaussian_filter(np.clip(samp / 5.0, 0, 1) ** 0.8, 1.0)
        big = np.asarray(Image.fromarray((samp * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC)).astype(np.float32) / 255
        base = np.empty((H, W, 3), np.float32)
        for c in range(3):
            base[..., c] = PAPER[c] + (WASH[c] - PAPER[c]) * big * 0.85
        return base

    def _world(self, f, zoom, center, k, close=False):
        W, H, P, ss = self.W, self.H, self.P, self.ss
        S = self.base_scale * zoom
        cx, cy = center if center is not None else (P.width / 2, P.height / 2 - 1.8)
        bg = Image.fromarray(np.clip(self._wash(f["R"], S, cx, cy), 0, 255).astype(np.uint8)).resize((W * ss, H * ss), Image.BILINEAR)
        d = ImageDraw.Draw(bg)
        sx_ = lambda x: ((x - cx) * S + W / 2) * ss
        sy_ = lambda y: ((cy - y) * S + H / 2) * ss
        gy = sy_(0.0)
        # seabed with simple chimneys
        pts = [(0, H * ss)]
        for px in range(0, W * ss + 40, 40):
            wx = (px / ss - W / 2) / S + cx
            pts.append((px, gy - (0.25 + 0.16 * math.sin(wx * 0.5) + 0.1 * math.sin(wx * 1.7 + 1.3)) * S * ss * 0.5))
        pts.append((W * ss, H * ss))
        d.polygon(pts, fill=GROUND)
        for vx in _vent_x(P):
            x = sx_(vx); hw = 1.0 * S * ss; top = gy - 1.5 * S * ss
            d.polygon([(x - hw * 1.5, gy), (x - hw * 0.5, top), (x + hw * 0.5, top), (x + hw * 1.5, gy)], fill=GROUND)

        x, y = f["x"], f["y"]
        px_, py_ = sx_(x), sy_(y)
        rp = P.radius * S * ss
        vis = (px_ > -4 * rp) & (px_ < W * ss + 4 * rp) & (py_ > -4 * rp) & (py_ < H * ss + 4 * rp)
        idx = np.flatnonzero(vis)
        soma = f["z"] > 0.5
        lw = max(2, int(rp * 0.17))

        bonds = f["bonds"]
        if len(bonds):
            bi, bj = bonds[:, 0], bonds[:, 1]
            blen = np.hypot(x[bi] - x[bj], y[bi] - y[bj])
            on = (vis[bi] | vis[bj]) & (blen < 2.8)
            for a_, b_ in zip(bi[on], bj[on]):
                col = _mix(SOMA, PAPER, 0.35) if (soma[a_] and soma[b_]) else _mix(GERM, PAPER, 0.35)
                d.line([px_[a_], py_[a_], px_[b_], py_[b_]], fill=col, width=max(2, int(rp * 0.55)))
        ph = k * 0.4
        for i in idx[np.argsort(py_[idx])]:
            cxp, cyp, R_ = px_[i], py_[i], rp * 0.97
            if soma[i]:
                if rp >= 3.5 * ss:
                    hd = float(f["heading"][i]) + math.pi
                    for off in (-0.3, 0.3):
                        tail = []
                        for t_ in np.linspace(0, 1, 9):
                            ang = hd + off * t_ + 0.5 * math.sin(ph + t_ * 5 + i) * t_
                            L = R_ * (1 + t_ * 2.4)
                            tail.append((cxp + math.cos(ang) * L, cyp - math.sin(ang) * L))
                        tail = [q for q in tail if q[1] < gy - 2]
                        if len(tail) > 1:
                            d.line(tail, fill=SOMA, width=max(1, int(rp * 0.1)))
                fill, edge = SOMA_FILL, SOMA
            else:
                fill, edge = GERM_FILL, GERM
            d.ellipse([cxp - R_, cyp - R_, cxp + R_, cyp + R_], fill=fill, outline=edge, width=lw)
            if close and rp >= 28 * ss:                          # nucleus, close-up only
                nr = R_ * 0.3
                d.ellipse([cxp - nr, cyp - nr, cxp + nr, cyp + nr], fill=_mix(fill, edge, 0.55))
        for gxp, gyp in zip(f["px"], f["py"]):
            gcx, gcy, gr = sx_(gxp), sy_(gyp), 1.1 * S * ss
            for kk in range(14):
                ang = kk / 14 * 6.283 + ph * 0.05
                d.line([gcx + math.cos(ang) * gr * 0.95, gcy + math.sin(ang) * gr * 0.95,
                        gcx + math.cos(ang) * gr * 1.45, gcy + math.sin(ang) * gr * 1.45], fill=GRAZER, width=max(2, int(gr * 0.06)))
            d.ellipse([gcx - gr, gcy - gr, gcx + gr, gcy + gr], fill=GRAZER_FILL, outline=GRAZER, width=max(2, int(gr * 0.07)))
            er = gr * 0.28
            d.ellipse([gcx - er, gcy - er, gcx + er, gcy + er], fill=PAPER)
        return bg.resize((W, H), Image.LANCZOS)

    # ------------------------------------------------------------------ act 0: title
    def _title(self, k, n):
        W, H = self.W, self.H
        a = _fade(k, n, 22, 14)
        img = self._world(self.frames[0], 1.3, (self.P.width / 2, 9.9), k)
        lay = self._overlay(); d = ImageDraw.Draw(lay)
        x0 = int(W * 0.06)
        d.text((x0, int(H * 0.30)), self.title, font=_font(int(H * 0.2), 600, "Fraunces"), fill=_rgba(INK, a))
        d.text((x0 + 4, int(H * 0.30) + int(H * 0.235)), self.subtitle, font=_font(int(H * 0.04), 400, "Fraunces"), fill=_rgba(MUTED, a))
        d.line([x0 + 4, int(H * 0.30) + int(H * 0.30), x0 + int(W * 0.08), int(H * 0.30) + int(H * 0.30)], fill=_rgba(GRAZER, a), width=3)
        return self._comp(img, lay)

    # ------------------------------------------------------------------ act II
    CAPTIONS = [
        (0.00, "Protocells", "Life feeds on the vents", "Cells take up chemicals welling out of hydrothermal vents, divide, and mutate."),
        (0.20, "Grazers arrive", "A new danger", "Grazers can only swallow small groups of cells. Bigger groups are safe."),
        (0.38, "Colonies form", "Staying together pays", "Cells whose daughters stay bonded form colonies that escape being eaten."),
        (0.62, "Division of labour", "Two kinds of cell", "Soma cells swim and never divide. Germ cells divide. The mix evolves."),
        (0.86, "A life cycle", "Colonies seed new colonies", "Germ cells shed single-celled offspring that start new colonies."),
    ]

    def _bio(self, k, n):
        f = self.frames[k]
        t = k / max(n - 1, 1)
        img = self._world(f, 1.3 + 0.1 * t, (self.P.width / 2, 9.9 + 0.8 * t), k)
        for j, (t0, kick, head, body) in enumerate(self.CAPTIONS):
            t1 = self.CAPTIONS[j + 1][0] if j + 1 < len(self.CAPTIONS) else 1.0
            if t0 <= t < t1:
                a = min(_ease((t - t0) * n / 22), _ease((t1 - t) * n / 22))
                img = self._caption(img, kick, head, body, a)
        img = self._legend(img)
        return self._timeline(img, f, t)

    def _timeline(self, img, f, t):
        W, H = self.W, self.H
        h = self.hist
        i_now = min(f["t"] // 10, len(h["t"]) - 1)
        lay = self._overlay(); d = ImageDraw.Draw(lay)
        x0, x1, y = int(W * 0.06), int(W * 0.94), int(H * 0.925)
        d.line([x0, y, x1, y], fill=_rgba(PAPER, 0.55), width=2)
        d.line([x0, y, x0 + (x1 - x0) * t, y], fill=_rgba(PAPER, 1.0), width=3)
        for j, (t0, kick, *_r) in enumerate(self.CAPTIONS):
            x = x0 + (x1 - x0) * t0
            active = t >= t0 and (j + 1 == len(self.CAPTIONS) or t < self.CAPTIONS[j + 1][0])
            d.ellipse([x - 4, y - 4, x + 4, y + 4], fill=_rgba(PAPER, 1.0 if t >= t0 else 0.6))
            d.text((x, y + 14), kick, font=_font(int(H * 0.0175), 600 if active else 500), fill=_rgba(PAPER, 1.0 if active else 0.7))
        x = x0 + (x1 - x0) * t
        d.ellipse([x - 7, y - 7, x + 7, y + 7], fill=_rgba(GRAZER_FILL, 1.0), outline=_rgba(PAPER, 1.0), width=3)
        txt = f"t = {f['t']:,}    {int(h['cells'][i_now]):,} cells    typical colony {h['cell_weighted_group'][i_now]:.0f}"
        d.text((int(W * 0.76), int(H * 0.085) + int(H * 0.15)), txt, font=_font(int(H * 0.0215), 500), fill=_rgba(INK, 0.85))
        return self._comp(img, lay)

    # ------------------------------------------------------------------ act III
    def _zoom(self, k, n):
        j = self.zoom_first + k
        f = self.frames[j]
        c = self.zoom_track[k]
        view_w = max(18.0, 6.6 * math.sqrt(max(c[2], 4.0)) * 0.62 * 2.9)
        zoom = (self.P.width / view_w) * (1.0 + 0.18 * _ease(k / max(n - 1, 1)))
        img = self._world(f, zoom, (float(c[0]), float(c[1]) - 0.12 * view_w * 0.5), j, close=True)
        img = self._caption(img, "Close-up", "One colony, two kinds of cell",
                            "Amber soma cells beat their flagella and carry the colony toward richer water. Teal germ cells divide.", _fade(k, n, 24, 24))
        return self._legend(img, _fade(k, n, 24, 24))

    # ------------------------------------------------------------------ act I
    def _raf_at(self, pk: int, p: float):
        if pk not in self._raf_cache:
            self._raf_cache[pk] = self.net.max_raf(self.u < p)
        return self._raf_cache[pk]

    def _chem(self, k, n):
        W, H = self.W, self.H
        net, ss = self.net, self.ss
        t = k / max(n - 1, 1)
        p_lo, p_hi = 1.5e-4, 2.5e-3
        p = p_lo * (p_hi / p_lo) ** _ease(t)
        pk = int(round(math.log(p / p_lo) / math.log(p_hi / p_lo) * 60))
        p_q = p_lo * (p_hi / p_lo) ** (pk / 60)
        mols, rxs = self._raf_at(pk, p_q)
        ignited = bool(rxs.any())

        img = Image.new("RGB", (W * ss, H * ss), PAPER)
        d = ImageDraw.Draw(img)
        cx, cy = W * 0.64, H * 0.50
        pos = np.zeros((net.n_mol, 2))
        for i, m in enumerate(net.mols):
            L = len(m)
            ang = 2 * math.pi * (int(m, 2) + 0.5) / (2 ** L) - math.pi / 2
            rad = (0.06 + 0.073 * (L - 1)) * H * 0.95
            pos[i] = ((cx + math.cos(ang) * rad) * ss, (cy + math.sin(ang) * rad) * ss)
        ci, rj = np.nonzero(self.u < p_q)
        p1 = net.rx[:, 2]
        is_raf = rxs[rj] & mols[ci]
        centre = np.array([cx * ss, cy * ss])
        order = np.random.default_rng(5).permutation(len(ci))
        nf = nb = 0
        for q in order:
            a_, j = ci[q], rj[q]
            tgt = p1[j]
            mid = (pos[a_] + pos[tgt]) / 2 * 0.62 + centre * 0.38
            if is_raf[q]:
                if nb < 650:
                    d.line([tuple(pos[a_]), tuple(mid), tuple(pos[tgt])], fill=_mix(GERM, PAPER, 0.45), width=ss); nb += 1
            elif nf < 520:
                d.line([tuple(pos[a_]), tuple(mid), tuple(pos[tgt])], fill=EDGE_FAINT, width=max(1, ss // 2)); nf += 1
        food = set(net.food.tolist())
        for i in range(net.n_mol):
            r_ = (2.0 + 0.5 * len(net.mols[i])) * ss
            x, y = pos[i]
            if i in food:
                d.ellipse([x - r_ * 1.5, y - r_ * 1.5, x + r_ * 1.5, y + r_ * 1.5], fill=SOMA_FILL, outline=SOMA, width=ss)
            elif mols[i]:
                d.ellipse([x - r_ * 1.25, y - r_ * 1.25, x + r_ * 1.25, y + r_ * 1.25], fill=GERM, outline=GERM, width=ss)
            else:
                d.ellipse([x - r_, y - r_, x + r_, y + r_], fill=NODE_FAINT)
        img = img.resize((W, H), Image.LANCZOS)

        if ignited:
            img = self._caption(img, "Chemistry", "A reaction network ignites",
                                f"{int(rxs.sum()):,} reactions now speed each other up and rebuild themselves from simple food molecules.", _fade(k, n, 18, 14))
        else:
            img = self._caption(img, "Chemistry", "A soup of short polymers",
                                "Every molecule speeds up a few reactions. Not yet enough to keep the chemistry going.", _fade(k, n, 18, 14))
        lay = self._overlay(); d2 = ImageDraw.Draw(lay)
        f1, f2, f3 = _font(int(H * 0.017), 600), _font(int(H * 0.06), 600, "Fraunces"), _font(int(H * 0.02), 500)
        x0, y0 = int(W * 0.06), int(H * 0.60)
        self._tracked(d2, (x0, y0), "CATALYSIS PROBABILITY", f1, _rgba(MUTED, 1), tracking=H * 0.0035)
        d2.text((x0, y0 + int(H * 0.03)), f"p = {p_q:.4f}", font=f2, fill=_rgba(INK, 1))
        tx0, tx1, ty = x0, x0 + int(W * 0.26), y0 + int(H * 0.13)
        lg = lambda v: (math.log(v) - math.log(p_lo)) / (math.log(p_hi) - math.log(p_lo))
        d2.line([tx0, ty, tx1, ty], fill=_rgba(RULE, 1), width=3)
        d2.line([tx0, ty, tx0 + (tx1 - tx0) * lg(p_q), ty], fill=_rgba(INK, 1), width=3)
        xm = tx0 + (tx1 - tx0) * lg(min(max(self.p_crit, p_lo), p_hi))
        d2.line([xm, ty - 10, xm, ty + 10], fill=_rgba(GRAZER, 1), width=3)
        d2.text((xm - 30, ty + 16), "ignition", font=f3, fill=_rgba(GRAZER, 1))
        d2.ellipse([tx0 + (tx1 - tx0) * lg(p_q) - 7, ty - 7, tx0 + (tx1 - tx0) * lg(p_q) + 7, ty + 7], fill=_rgba(INK, 1))
        yy = int(H * 0.86)
        for name, fill, edge in (("Food molecule", SOMA_FILL, SOMA), ("In the self-sustaining network", GERM, GERM), ("Other molecule", NODE_FAINT, NODE_FAINT)):
            d2.ellipse([x0, yy + 5, x0 + 14, yy + 19], fill=_rgba(fill, 1), outline=_rgba(edge, 1), width=2)
            d2.text((x0 + 26, yy), name, font=f3, fill=_rgba(INK, 1)); yy += int(H * 0.034)
        return self._comp(img, lay)

    # ------------------------------------------------------------------ findings
    def _end(self, k, n):
        W, H = self.W, self.H
        a = _fade(k, n, 20, 20)
        img = Image.new("RGB", (W, H), PAPER)
        lay = self._overlay(); d = ImageDraw.Draw(lay)
        s = self.stats
        x0 = int(W * 0.06)
        self._tracked(d, (x0, int(H * 0.13)), "WHAT THE SIMULATION FOUND", _font(int(H * 0.018), 600), _rgba(GRAZER, a), tracking=H * 0.0035)
        d.text((x0, int(H * 0.17)), "Chemistry ignites. Colonies pay off.", font=_font(int(H * 0.075), 600, "Fraunces"), fill=_rgba(INK, a))
        items = [(s.get("p_critical_label", "-"), "Chemistry. The catalysis probability p at which a self-sustaining reaction network appears. It switches on abruptly.", GERM),
                 (s.get("group_ratio_label", "-"), "Colony size. Typical colony size with grazers compared with the same world without them.", GRAZER),
                 (s.get("soma_label", "-"), "Division of labour. Share of cells in colonies that evolved into non-dividing soma.", SOMA)]
        colw = int(W * 0.26)
        fb, fl = _font(int(H * 0.12), 600, "Fraunces"), _font(int(H * 0.0235), 400)
        for j, (big, small, col) in enumerate(items):
            x = x0 + j * (colw + int(W * 0.035))
            d.line([x, int(H * 0.42), x + colw, int(H * 0.42)], fill=_rgba(RULE, a), width=2)
            d.text((x, int(H * 0.45)), big, font=fb, fill=_rgba(col, a))
            y = int(H * 0.62)
            for ln in self._wrap(d, small, fl, colw):
                d.text((x, y), ln, font=fl, fill=_rgba(MUTED, a)); y += int(H * 0.034)
        d.text((x0, int(H * 0.90)), "Toy models: they show mechanisms, not the real history of life on Earth.", font=_font(int(H * 0.0215), 400), fill=_rgba(MUTED, a))
        return self._comp(img, lay)


# --------------------------------------------------------------------------- driver
def _render_one(args):
    i, out_dir = args
    img = _G["cine"].frame(i)
    img.save(Path(out_dir) / f"f_{i:05d}.png", compress_level=1)
    return i


def render_film(cine: Cinematic, out_mp4: str | Path, workers: int = 2, progress=None, poster: str | Path | None = None,
                frames_dir: str | Path | None = None, only: list[int] | None = None) -> dict:
    """Render every frame (parallel) and encode H.264. ``only`` renders just those frame indices (for previews/stills)."""
    import imageio_ffmpeg
    out_mp4 = Path(out_mp4)
    if frames_dir:
        tmp = Path(frames_dir)
    else:
        from tools.scratch import make_scratch    # app-data temp, never the system temp
        tmp = make_scratch("origin_frames_")
    tmp.mkdir(parents=True, exist_ok=True)
    _G["cine"] = cine
    todo = list(only) if only is not None else list(range(cine.total))
    done = 0
    keep_frames = bool(frames_dir) or only is not None
    try:
        if hasattr(os, "fork") and sys.platform.startswith("linux"):
            with get_context("fork").Pool(max(1, workers)) as pool:
                for _ in pool.imap_unordered(_render_one, [(i, str(tmp)) for i in todo], chunksize=4):
                    done += 1
                    if progress and done % 20 == 0:
                        progress(done, len(todo))
        else:
            with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
                for _ in pool.map(_render_one, [(i, str(tmp)) for i in todo]):
                    done += 1
                    if progress and done % 20 == 0:
                        progress(done, len(todo))
        if poster is not None:
            j = cine.segments[0].n + cine.segments[1].n + int(cine.segments[2].n * 0.93)
            src = tmp / f"f_{j:05d}.png"
            if not src.exists():
                _render_one((j, str(tmp)))
            Image.open(src).convert("RGB").save(poster, quality=96)
        if only is None:
            cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-framerate", str(cine.fps), "-i", str(tmp / "f_%05d.png"),
                   "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out_mp4)]
            subprocess.run(cmd, check=True)
        return {"frames": len(todo), "frames_dir": str(tmp) if keep_frames else None, "fps": cine.fps, "duration_s": round(cine.total / cine.fps, 1)}
    finally:
        if not keep_frames:
            shutil.rmtree(tmp, ignore_errors=True)
