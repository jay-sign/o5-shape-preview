"""Quiet, high-resolution stills. The world is drawn like a floor plan; agents are the only saturated things.

Everything is drawn at 3x and downsampled, so edges are clean at any size. Pillow only.
"""
from __future__ import annotations

import glob
import os
from functools import lru_cache
from typing import Optional

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import morphology, theme
from .engine import Sim

SS = 3  # supersampling


def _rgba(hexcol: str, a: float = 1.0):
    r, g, b = theme.hex_to_rgb(hexcol)
    return (r, g, b, int(255 * a))


@lru_cache(maxsize=32)
def _font(px: int, weight: str = "Medium", mono: bool = False) -> ImageFont.FreeTypeFont:
    names = (["DejaVuSansMono", "LiberationMono-Regular"] if mono else [f"Inter-{weight}", "Inter-Regular", "LiberationSans-Regular", "DejaVuSans"])
    roots = ["/usr/share/fonts", "/usr/local/share/fonts", os.path.expanduser("~/.fonts"), "/Library/Fonts", "/System/Library/Fonts",
             "C:/Windows/Fonts"]
    for n in names:
        for r in roots:
            hit = glob.glob(os.path.join(r, "**", n + ".*"), recursive=True)
            hit = [h for h in hit if h.lower().endswith((".otf", ".ttf"))]
            if hit:
                try:
                    return ImageFont.truetype(hit[0], px)
                except OSError:
                    pass
    try:
        return ImageFont.load_default(px)
    except TypeError:
        return ImageFont.load_default()


def _components(mask: np.ndarray):
    """4-connected components of a boolean grid: list of arrays of (y, x)."""
    H, W = mask.shape
    seen = np.zeros_like(mask)
    out = []
    for y0, x0 in np.argwhere(mask):
        if seen[y0, x0]:
            continue
        stack, cells = [(y0, x0)], []
        seen[y0, x0] = True
        while stack:
            y, x = stack.pop()
            cells.append((y, x))
            for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= ny < H and 0 <= nx < W and mask[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    stack.append((ny, nx))
        out.append(np.array(cells))
    return out


def render_sim(sim: Sim, path: Optional[str] = None, *, scale: int = 24, theme_name: str = "light",
               highlight: bool = False, title: Optional[str] = None, subtitle: Optional[str] = None,
               legend: bool = True, labels: bool = True, trails: Optional[np.ndarray] = None) -> Image.Image:
    """Draw the current state of ``sim``.

    ``highlight`` rings agents that currently satisfy their species' requirements.
    ``labels``    names floor zones in small caps.   ``trails`` is a (K, n, 2) array of recent positions.
    """
    tk = theme.tokens(theme_name)
    w = sim.world
    s = scale * SS
    W, H = sim.W, sim.H
    M = int(1.0 * s)
    head = int(2.0 * s) if (title or subtitle) else int(0.2 * s)
    foot = int(2.0 * s) if legend else int(0.2 * s)
    img = Image.new("RGBA", (W * s + 2 * M, H * s + head + foot), _rgba(tk["bg"]))
    ox, oy = M, head
    d = ImageDraw.Draw(img)
    mats = {m.id: m for m in w.materials}
    wall_ink = _rgba(tk["wall"])
    d.rounded_rectangle([ox, oy, ox + W * s, oy + H * s], radius=int(s * 0.45), fill=_rgba(tk["paper"]))

    # --- floor zones: soft tint, hairline edge, quiet label
    fl = sim.floor.reshape(H, W)
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    for mid in np.unique(fl[fl > 0]):
        col = theme.material_color(mats[int(mid)], tk)
        for y, x in np.argwhere(fl == mid):
            od.rectangle([ox + x * s, oy + y * s, ox + (x + 1) * s - 1, oy + (y + 1) * s - 1], fill=_rgba(col, 0.16 if theme_name == "light" else 0.2))
        for y, x in np.argwhere(fl == mid):
            x0, y0 = ox + x * s, oy + y * s
            for (dy, dx, line) in ((-1, 0, (x0, y0, x0 + s, y0)), (1, 0, (x0, y0 + s, x0 + s, y0 + s)),
                                   (0, -1, (x0, y0, x0, y0 + s)), (0, 1, (x0 + s, y0, x0 + s, y0 + s))):
                ny, nx = y + dy, x + dx
                if not (0 <= ny < H and 0 <= nx < W) or fl[ny, nx] != mid:
                    od.line(line, fill=_rgba(col, 0.55), width=SS)
    img = Image.alpha_composite(img, ov)
    d = ImageDraw.Draw(img)
    if labels:
        for mid in np.unique(fl[fl > 0]):
            comp = max(_components(fl == mid), key=len)
            cy, cx = comp.mean(0)
            col = theme.material_color(mats[int(mid)], tk)
            txt = mats[int(mid)].name.upper()
            f = _font(int(s * 0.34), "SemiBold")
            tw = d.textlength(txt, font=f) + len(txt) * s * 0.03
            x = ox + (cx + .5) * s - tw / 2
            for ch in txt:
                d.text((x, oy + (cy + .5) * s - s * 0.2), ch, font=f, fill=_rgba(theme.mix(col, tk["ink"], 0.25), 0.8))
                x += d.textlength(ch, font=f) + s * 0.03

    # --- solids: merged ink shapes, only convex corners are rounded
    ob = sim.obj.reshape(H, W)
    solid_ids = [m.id for m in w.materials if m.solid]
    r = int(s * 0.28)
    for mid in solid_ids:
        m = mats[mid]
        mask = ob == mid
        if not mask.any():
            continue
        col = _rgba(theme.material_color(m, tk))
        door = m.unlocked_by is not None
        for y, x in np.argwhere(mask):
            n, so, we, ea = (mask[y - 1, x] if y else False), (mask[y + 1, x] if y < H - 1 else False), (mask[y, x - 1] if x else False), (mask[y, x + 1] if x < W - 1 else False)
            if door:
                d.rounded_rectangle([ox + x * s + s * .08, oy + y * s + s * .08, ox + (x + 1) * s - s * .08, oy + (y + 1) * s - s * .08], radius=int(s * .2), fill=col)
                d.rounded_rectangle([ox + x * s + s * .42, oy + y * s + s * .25, ox + x * s + s * .58, oy + y * s + s * .75], radius=int(s * .08), fill=_rgba(tk["paper"]))
            else:
                d.rounded_rectangle([ox + x * s, oy + y * s, ox + (x + 1) * s - 1, oy + (y + 1) * s - 1], radius=r, fill=col,
                                    corners=(not (n or we), not (n or ea), not (so or ea), not (so or we)))
    # --- objects: food = dot with a halo, other = ring
    for mid in np.unique(ob[ob > 0]):
        m = mats[int(mid)]
        if m.solid:
            continue
        col = theme.material_color(m, tk)
        for y, x in np.argwhere(ob == mid):
            cx, cy = ox + (x + .5) * s, oy + (y + .5) * s
            if m.edible:
                for rr, a in ((s * .30, .18), (s * .18, 1)):
                    d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=_rgba(col, a) if a < 1 else _rgba(col))
            else:
                q = s * .26
                d.ellipse([cx - q, cy - q, cx + q, cy + q], outline=_rgba(col), width=int(s * .09))
                d.ellipse([cx - s * .07, cy - s * .07, cx + s * .07, cy + s * .07], fill=_rgba(col))

    n = sim.n
    alive = sim.alive[:n]
    colors = {sp.id: sp.color for sp in w.species_list}
    X, Y = ox + sim.x[:n] * s, oy + sim.y[:n] * s
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    if trails is not None and len(trails):
        K = len(trails)
        for k in range(K - 1):
            a = 0.30 * (k + 1) / K
            for i in np.flatnonzero(alive[:trails.shape[1]]):
                od.line([ox + trails[k, i, 0] * s, oy + trails[k, i, 1] * s, ox + trails[k + 1, i, 0] * s, oy + trails[k + 1, i, 1] * s],
                        fill=_rgba(colors[int(sim.sp[i])], a), width=int(s * .1))
    bdy = sim.spec.body
    morph = getattr(bdy, "is_morph", False)
    j_speed, j_sight = bdy.index("speed"), bdy.index("sight")
    szs = sim.sz[:n]
    if j_speed is not None or j_sight is not None:
        for i in np.flatnonzero(alive):
            c = colors[int(sim.sp[i])]
            ri = s * 0.34 * szs[i]
            if j_sight is not None:                      # sight aura: a faint ring, wider for longer eyes
                tr = bdy.traits[j_sight]
                f = (sim.ph[i, j_sight] - tr.low) / (tr.high - tr.low)
                q = ri * (1.25 + 1.5 * f)
                od.ellipse([X[i] - q, Y[i] - q, X[i] + q, Y[i] + q], outline=_rgba(c, 0.30), width=max(1, int(s * .035)))
            if j_speed is not None:                      # flagellum: longer and livelier for faster bodies
                tr = bdy.traits[j_speed]
                f = (sim.ph[i, j_speed] - tr.low) / (tr.high - tr.low)
                vx, vy = float(sim.vx[i]), float(sim.vy[i])
                m_ = (vx * vx + vy * vy) ** .5
                ux, uy = (-vx / m_, -vy / m_) if m_ > 0.02 else (-1.0, 0.0)
                L = s * (0.45 + 1.1 * f)
                px_, py_ = -uy, ux
                pts = []
                for k in range(9):
                    u = k / 8
                    wob = np.sin(sim.t * 0.55 + i * 1.7 - k * 0.9) * s * (0.05 + 0.10 * f) * u
                    pts.append((X[i] + ux * (ri * .8 + L * u) + px_ * wob, Y[i] + uy * (ri * .8 + L * u) + py_ * wob))
                for k in range(8):
                    od.line([pts[k], pts[k + 1]], fill=_rgba(c, 0.78 - 0.4 * k / 8), width=max(1, int(ri * 0.45 * (1 - k / 9))))
    for i in np.flatnonzero(~alive):
        od.ellipse([X[i] - s * .06, Y[i] - s * .06, X[i] + s * .06, Y[i] + s * .06], fill=_rgba(tk["mute"], 0.55))
    img = Image.alpha_composite(img, ov)
    # depth: soft shadow in light mode, soft glow in dark mode
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    rad0 = s * 0.34
    for i in np.flatnonzero(alive):
        rad = rad0 * szs[i]
        if tk["glow"]:
            c = _rgba(colors[int(sim.sp[i])], tk["glow"])
            sd.ellipse([X[i] - rad * 1.7, Y[i] - rad * 1.7, X[i] + rad * 1.7, Y[i] + rad * 1.7], fill=c)
        else:
            sd.ellipse([X[i] - rad, Y[i] - rad + s * .12, X[i] + rad, Y[i] + rad + s * .12], fill=(20, 24, 22, int(255 * tk["shadow"])))
    img = Image.alpha_composite(img, sh.filter(ImageFilter.GaussianBlur(s * (0.30 if tk["glow"] else 0.12))))
    d = ImageDraw.Draw(img)

    ok_mask = np.zeros(n, bool)
    if highlight and not sim.open_cfg:
        for sp in w.species_list:
            if sp.requirements:
                j = sim.judge(sp)
                ok_mask[j["idx"]] = j["ok"] & alive[j["idx"]]
    for i in np.flatnonzero(alive):
        rad = rad0 * szs[i]
        c = _rgba(colors[int(sim.sp[i])])
        vx, vy = float(sim.vx[i]), float(sim.vy[i])
        sp_ = (vx * vx + vy * vy) ** .5
        if ok_mask[i]:
            q = rad + s * .12
            d.ellipse([X[i] - q, Y[i] - q, X[i] + q, Y[i] + q], outline=_rgba(tk["good"]), width=int(s * .07))
        if morph:
            _draw_organism(d, sim, i, X[i], Y[i], rad, colors[int(sim.sp[i])], tk, s)
            continue
        d.ellipse([X[i] - rad, Y[i] - rad, X[i] + rad, Y[i] + rad], fill=c, outline=_rgba(tk["paper"]), width=int(s * .06))
        if sp_ > 0.02:                                   # a pale dot toward the direction of travel: heading, without clutter
            ex, ey = X[i] + vx / sp_ * s * .15, Y[i] + vy / sp_ * s * .15
            d.ellipse([ex - s * .075, ey - s * .075, ex + s * .075, ey + s * .075], fill=_rgba(tk["paper"], 0.92))

    # --- typography: small, quiet, tabular
    if title:
        d.text((M, int(.35 * s)), title, font=_font(int(s * .62), "SemiBold"), fill=_rgba(tk["ink"]))
    if subtitle:
        d.text((M, int(1.3 * s)), subtitle, font=_font(int(s * .4), "Regular"), fill=_rgba(tk["mute"]))
    if legend:
        f, fm = _font(int(s * .6), "Medium"), _font(int(s * .52), mono=True)
        x, y = M, oy + H * s + int(.7 * s)
        for sp in w.species_list:
            cnt = int(((sim.sp[:n] == sp.id) & alive).sum())
            d.ellipse([x, y + s * .06, x + s * .3, y + s * .36], fill=_rgba(sp.color))
            d.text((x + s * .5, y), sp.name, font=f, fill=_rgba(tk["ink"]))
            x += s * .5 + d.textlength(sp.name, font=f) + s * .25
            d.text((x, y + s * .02), str(cnt), font=fm, fill=_rgba(tk["mute"]))
            x += d.textlength(str(cnt), font=fm) + s * .9
        t = f"step {sim.t}" + (f" / {sim.max_steps}" if not sim.open_cfg else "")
        d.text((ox + W * s - d.textlength(t, font=fm), y + s * .02), t, font=fm, fill=_rgba(tk["mute"]))

    img = img.resize((img.width // SS, img.height // SS), Image.LANCZOS).convert("RGB")
    if path:
        img.save(path)
    return img


def _geom(sim, i):
    cache = sim.__dict__.setdefault("_geom_cache", {})
    u = int(sim.uid[i])
    if u not in cache:
        if len(cache) > 4000: cache.clear()
        cache[u] = sim.spec.body.geometry(sim.ph[i])
    return cache[u]


def _draw_organism(d, sim, i, x, y, rad, color, tk, s):
    """One morphology body: organs under the outline, armour rim, mouth, nucleus. Every part comes from genes."""
    dark = theme.mix(color, tk["ink"], 0.45) if tk["ink"] != color else color
    g = _geom(sim, i)
    for role, kind, data, wd in morphology.paths(g, x, y, rad, float(sim.hdg[i]), sim.t, i * 1.7):
        if kind == "poly":
            fill = {"body": color, "spike": dark, "mouth": theme.mix(color, tk["ink"], 0.6)}[role]
            d.polygon(data, fill=_rgba(fill))
            if role == "body":
                d.line(data + [data[0]], fill=_rgba(tk["paper"]), width=max(1, int(s * .05)), joint="curve")
        elif kind == "line":
            col = _rgba(dark if role == "rim" else color, 0.8 if role == "flagellum" else 0.95)
            d.line(data, fill=col, width=max(1, int(rad * wd * (1.0 if role != "feeler" else 1.0))), joint="curve")
        else:
            xx, yy, rr = data
            if role == "nucleus": d.ellipse([xx - rr, yy - rr, xx + rr, yy + rr], fill=_rgba(tk["paper"], 0.9))
            else: d.ellipse([xx - rr, yy - rr, xx + rr, yy + rr], fill=_rgba(color))


def record_gif(sim: Sim, path: str, *, steps: int = 200, every: int = 2, fps: int = 20, scale: int = 16,
               trail: int = 8, **kw) -> str:
    """Step ``sim`` and save an animated GIF, with short fading trails (``trail=0`` turns them off)."""
    frames, hist = [], []
    for t in range(steps):
        sim.step()
        hist.append(np.stack([sim.x[:sim.n], sim.y[:sim.n]], 1).copy())
        hist = hist[-(trail * every + 1):]
        if t % every == 0:
            tr = None
            if trail and len(hist) > 1:
                m = min(len(h) for h in hist)
                tr = np.stack([h[:m] for h in hist[::every]])
            frames.append(render_sim(sim, scale=scale, trails=tr, **kw).convert("P", palette=Image.ADAPTIVE, colors=160, dither=Image.NONE))
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=int(1000 / fps), loop=0, optimize=True)
    return path
