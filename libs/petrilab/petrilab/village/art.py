"""Illustrated village maps.

``render_base(V)`` paints everything that never moves (grass, streets, water, houses, trees, fences, stalls) as a
supersampled picture. Everything that changes (carts, items, bridges, gates, travellers) is drawn on top by the
presentation page, so one picture serves every frame of a replay.

    img = render_base(generate(7), theme="day")       # PIL image, 14 px per cell
    img.save("village.webp", quality=82)
"""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy.ndimage import distance_transform_edt, gaussian_filter

from .gen import BRIDGE, FENCE, GATE, GRASS, HOUSE, PLAZA, ROAD, ROCK, SOLIDDECOR, TREE, WATER, Village

THEMES = {
    "day": dict(grass=("#b9d49b", "#aecb8e"), grass_dark="#9dbd80", road="#efe4c9", road_edge="#d6c49d", road_dot="#d9c9a4",
                plaza="#f4ead2", water=("#a9d6e6", "#6fb0d0"), shore="#e3f2ee", wall="#f5eddc", wall_shade="#dccfb3",
                roofs=["#c8664a", "#5f80a6", "#d8a43f", "#7b9f80", "#9b6c8d", "#4f9ba1"], tree=["#5f9358", "#6fa566", "#4c7e50"],
                tree_dark="#3f6b45", rock="#b6b8b1", wood="#a77b4f", wood_dark="#7d5a38", shadow=(38, 62, 52, 70), window="#9fc1d4",
                light=0.0),
    "dusk": dict(grass=("#4b6e6b", "#446764"), grass_dark="#3a5c5c", road="#8f8672", road_edge="#6f6857", road_dot="#7b735f",
                 plaza="#9b927c", water=("#2f5a78", "#1f4260"), shore="#5b8aa0", wall="#c9bda4", wall_shade="#a69b84",
                 roofs=["#9c4d43", "#44607f", "#a98336", "#587b62", "#745774", "#3b7a80"], tree=["#35604f", "#2f5748", "#274c40"],
                 tree_dark="#1f3f37", rock="#7d8582", wood="#7b5d40", wood_dark="#5a432d", shadow=(8, 20, 28, 105), window="#f6d98a",
                 light=1.0),
}


def _hex(c, a=255):
    c = c.lstrip("#")
    return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), a)


def _lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(len(a)))


def _soft(mask: np.ndarray, size, blur: float, noise: np.ndarray | None = None, amp: float = 0.0, level: int = 128):
    """Cell mask -> smooth, organically wobbly L mask at ``size`` (w, h)."""
    im = Image.fromarray((mask.astype(np.uint8) * 255)).resize(size, Image.BICUBIC).filter(ImageFilter.GaussianBlur(blur))
    a = np.asarray(im, np.float32)
    if noise is not None: a = a + amp * noise
    return Image.fromarray(((a > level) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(max(0.6, blur * 0.12)))


def _noise(h, w, size, sigma, seed):
    r = np.random.default_rng(seed).standard_normal((h, w)).astype(np.float32)
    r = gaussian_filter(r, sigma)
    r = (r - r.mean()) / (r.std() + 1e-6)
    return np.asarray(Image.fromarray(r).resize(size, Image.BICUBIC), np.float32)


def render_base(V: Village, theme: str = "day", cell: int = 14, ss: int = 3) -> Image.Image:
    P = THEMES[theme]
    u = cell * ss                                   # pixels per cell while painting
    W, H = V.W, V.H
    size = (W * u, H * u)
    rng = np.random.default_rng(V.seed * 7 + 3)
    K = V.kind

    # ---- ground ------------------------------------------------------------------------------------------------------
    n1 = _noise(H * 2, W * 2, size, 2.2, V.seed + 1)
    t = np.clip(0.5 + 0.22 * n1, 0, 1)[..., None]
    g0, g1 = np.array(_hex(P["grass"][0])[:3], np.float32), np.array(_hex(P["grass"][1])[:3], np.float32)
    ground = g0 * (1 - t) + g1 * t
    n2 = _noise(H * 6, W * 6, size, 1.0, V.seed + 2)
    ground += (n2[..., None] * 2.2)
    img = Image.fromarray(np.clip(ground, 0, 255).astype(np.uint8)).convert("RGBA")

    wob = _noise(H * 3, W * 3, size, 1.4, V.seed + 3)
    blur = u * 0.32

    # water (rivers, lakes, ponds, and the stretch under every bridge)
    wmask = (K == WATER) | (K == BRIDGE)
    wm = _soft(wmask, size, blur, wob, u * 0.5)
    d = distance_transform_edt(np.asarray(wm.resize((size[0] // 4, size[1] // 4)), np.uint8) > 127).astype(np.float32)
    d = np.asarray(Image.fromarray(d).resize(size, Image.BILINEAR), np.float32) / (u * 0.25)
    deep = np.clip(d / 2.6, 0, 1)[..., None]
    w0, w1 = np.array(_hex(P["water"][0])[:3], np.float32), np.array(_hex(P["water"][1])[:3], np.float32)
    wcol = w0 * (1 - deep) + w1 * deep
    wcol += _noise(H * 4, W * 4, size, 1.2, V.seed + 4)[..., None] * 3.0
    water_img = Image.fromarray(np.clip(wcol, 0, 255).astype(np.uint8)).convert("RGBA")
    # shore foam: a lighter ring just inside the edge, and a darker bank outside
    bank = wm.filter(ImageFilter.MaxFilter(int(u * 0.5) // 2 * 2 + 1)).filter(ImageFilter.GaussianBlur(u * 0.12))
    bank_a = np.asarray(bank, np.float32) / 255 - np.asarray(wm, np.float32) / 255
    bank_layer = Image.new("RGBA", size, _hex(P["grass_dark"], 0))
    bank_layer.putalpha(Image.fromarray((np.clip(bank_a, 0, 1) * 150).astype(np.uint8)))
    bank_layer = Image.alpha_composite(Image.new("RGBA", size, (0, 0, 0, 0)), Image.merge("RGBA", (*Image.new("RGB", size, _hex(P["grass_dark"])[:3]).split(), bank_layer.getchannel("A"))))
    img = Image.alpha_composite(img, bank_layer)
    foam = np.clip(1 - d / 0.9, 0, 1)
    foam_img = Image.merge("RGBA", (*Image.new("RGB", size, _hex(P["shore"])[:3]).split(),
                                    Image.fromarray((foam * 170).astype(np.uint8))))
    water_img = Image.alpha_composite(water_img, foam_img)
    img.paste(water_img, (0, 0), wm)

    # streets and squares: rounded, with a darker rim and a scatter of cobbles
    rmask = np.isin(K, (ROAD, PLAZA, GATE)) | (V_decor_cells(V))
    rm = _soft(rmask, size, u * 0.28, wob, u * 0.28)
    rim = rm.filter(ImageFilter.MaxFilter(int(u * 0.2) // 2 * 2 + 1))
    img.paste(Image.new("RGBA", size, _hex(P["road_edge"])), (0, 0), rim)
    img.paste(Image.new("RGBA", size, _hex(P["road"])), (0, 0), rm)
    pm = _soft(K == PLAZA, size, u * 0.3, wob, u * 0.2)
    img.paste(Image.new("RGBA", size, _hex(P["plaza"])), (0, 0), pm)
    dots = Image.new("RGBA", size, (0, 0, 0, 0))
    dd = ImageDraw.Draw(dots)
    ys, xs = np.nonzero(rmask)
    for y, x in zip(ys, xs):
        for _ in range(4):
            px, py = (x + rng.random()) * u, (y + rng.random()) * u
            r = u * rng.uniform(.045, .1)
            dd.ellipse((px - r, py - r * .8, px + r, py + r * .8), fill=_hex(P["road_dot"], 140))
    dots.putalpha(Image.fromarray(np.minimum(np.asarray(dots.getchannel("A")), np.asarray(rm))))
    img = Image.alpha_composite(img, dots)

    # grass tufts
    tuf = Image.new("RGBA", size, (0, 0, 0, 0)); td = ImageDraw.Draw(tuf)
    free = (K == GRASS)
    ys, xs = np.nonzero(free)
    for y, x in zip(ys, xs):
        if rng.random() < .5:
            px, py = (x + rng.random()) * u, (y + rng.random()) * u
            s = u * .12
            td.line((px, py, px - s * .5, py - s * 1.2), fill=_hex(P["grass_dark"], 170), width=max(1, ss // 2 + 1))
            td.line((px, py, px + s * .5, py - s), fill=_hex(P["grass_dark"], 170), width=max(1, ss // 2 + 1))
    img = Image.alpha_composite(img, tuf)

    # ---- shadows (one blurred layer for everything standing) -------------------------------------------------------
    sh = Image.new("RGBA", size, (0, 0, 0, 0)); sd = ImageDraw.Draw(sh)
    off = u * 0.16
    for h in V.houses:
        sd.rounded_rectangle(((h["x"] - .05) * u + off, (h["y"] - .1) * u + off * 1.4, (h["x"] + h["w"] + .05) * u + off * 1.3, (h["y"] + h["h"]) * u + off * 1.6), radius=u * .2, fill=P["shadow"])
    for x, y, v in V.trees:
        r = u * (0.78 if v < 2 else 0.6)
        sd.ellipse(((x + .5) * u - r + off, (y + .6) * u - r * .8 + off * 1.4, (x + .5) * u + r + off, (y + .6) * u + r * .8 + off * 1.4), fill=P["shadow"])
    ys, xs = np.nonzero(K == ROCK)
    for y, x in zip(ys, xs):
        sd.ellipse(((x + .1) * u + off, (y + .35) * u + off, (x + .95) * u + off, (y + .95) * u + off), fill=P["shadow"])
    sh = sh.filter(ImageFilter.GaussianBlur(u * 0.12))
    img = Image.alpha_composite(img, sh)

    d = ImageDraw.Draw(img)

    # ---- fences ----------------------------------------------------------------------------------------------------
    fence = (K == FENCE) | (K == GATE)
    wood, wood_d = _hex(P["wood"]), _hex(P["wood_dark"])
    ys, xs = np.nonzero(K == FENCE)
    fset = set(zip(xs.tolist(), ys.tolist()))
    for x, y in fset:
        cx, cy = (x + .5) * u, (y + .5) * u
        for dx, dy in ((1, 0), (0, 1)):
            if (x + dx, y + dy) in fset:
                for k in (-.14, .14):
                    ox, oy = (k * u if dx == 0 else 0), (k * u if dy == 0 else 0)
                    d.line((cx + ox, cy + oy, cx + dx * u + ox, cy + dy * u + oy), fill=wood, width=max(2, int(u * .07)))
    for x, y in fset:
        cx, cy = (x + .5) * u, (y + .5) * u
        r = u * .1
        d.rounded_rectangle((cx - r, cy - r * 1.3, cx + r, cy + r * 1.3), radius=r * .5, fill=wood_d)
    # posts beside each gate and each bridge landing
    for b in V.barriers:
        cs = b["cells"]
        xs_, ys_ = [c[0] for c in cs], [c[1] for c in cs]
        if b["kind"] == "gate":
            x0, x1, y0, y1 = min(xs_), max(xs_), min(ys_), max(ys_)
            for (px, py) in ((x0 - .08, y0 - .08), (x1 + 1.08, y0 - .08), (x0 - .08, y1 + 1.08), (x1 + 1.08, y1 + 1.08)):
                r = u * .17
                d.rounded_rectangle((px * u - r, py * u - r, px * u + r, py * u + r), radius=r * .4, fill=wood_d)
        else:
            x0, x1, y0, y1 = min(xs_), max(xs_), min(ys_), max(ys_)
            for (px, py) in ((x0, y0), (x1 + 1, y0), (x0, y1 + 1), (x1 + 1, y1 + 1)):
                r = u * .12
                d.ellipse((px * u - r, py * u - r, px * u + r, py * u + r), fill=wood_d)
                d.ellipse((px * u - r * .55, py * u - r * .55, px * u + r * .55, py * u + r * .55), fill=wood)

    # ---- things that stand, back to front --------------------------------------------------------------------------
    items = []
    for h in V.houses: items.append((h["y"] + h["h"], "house", h))
    for x, y, v in V.trees: items.append((y + .9, "tree", (x, y, v)))
    ys, xs = np.nonzero(K == ROCK)
    for y, x in zip(ys, xs): items.append((y + .8, "rock", (x, y)))
    for dc in V.decor: items.append((dc["y"] + 1.2, "decor", dc))
    items.append((V.target[1] + 1, "festival", V.target))
    items.append((V.start[1] + 1, "start", V.start))
    items.sort(key=lambda t: t[0])
    roofs = [_hex(c) for c in P["roofs"]]
    trees = [_hex(c) for c in P["tree"]]
    for _, k, o in items:
        if k == "tree":
            x, y, v = o
            cx, cy = (x + .5) * u + ((x * 7 + y * 3) % 5 - 2) * u * .03, (y + .5) * u
            tc = trees[(x * 3 + y * 5 + v) % 3]
            if v == 2:
                for i, (dy, s) in enumerate(((.5, .56), (.12, .46), (-.22, .34))):
                    c = _lerp(tc, (255, 255, 255, 255), .08 * i)
                    d.polygon([(cx, cy + (dy - s * 1.15) * u), (cx - s * u, cy + dy * u + s * .5 * u), (cx + s * u, cy + dy * u + s * .5 * u)], fill=c)
            else:
                r = u * (.7 if v == 0 else .62)
                d.ellipse((cx - r, cy - r * .95, cx + r, cy + r * .75), fill=_hex(P["tree_dark"]))
                d.ellipse((cx - r * .92, cy - r * 1.05, cx + r * .9, cy + r * .62), fill=tc)
                d.ellipse((cx - r * .55, cy - r * 1.0, cx + r * .2, cy - r * .35), fill=_lerp(tc, (255, 255, 240, 255), .22))
        elif k == "rock":
            x, y = o
            d.ellipse(((x + .12) * u, (y + .3) * u, (x + .92) * u, (y + .9) * u), fill=_lerp(_hex(P["rock"]), (0, 0, 0, 255), .18))
            d.ellipse(((x + .16) * u, (y + .26) * u, (x + .8) * u, (y + .74) * u), fill=_hex(P["rock"]))
        elif k == "house":
            _house(d, o, u, P, roofs, theme)
        elif k == "decor":
            _decor(d, o, u, P, roofs)
        elif k == "festival":
            _festival(d, o, u, P)
        elif k == "start":
            _start(d, o, u, P)
    # vignette and a soft light wash keep the map calm
    vg = Image.new("L", size, 0)
    arr = np.asarray(vg, np.float32)
    yy, xx = np.mgrid[0:size[1], 0:size[0]]
    dist = np.hypot((xx / size[0] - .5) * 1.25, (yy / size[1] - .5) * 1.5)
    arr = np.clip((dist - .52) * 90, 0, 60 if theme == "day" else 95)
    vig = Image.merge("RGBA", (*Image.new("RGB", size, (20, 40, 36)).split(), Image.fromarray(arr.astype(np.uint8))))
    img = Image.alpha_composite(img, vig)
    return img.resize((W * cell, H * cell), Image.LANCZOS).convert("RGB")


def V_decor_cells(V: Village) -> np.ndarray:
    m = np.zeros((V.H, V.W), bool)
    for dc in V.decor:
        if 0 <= dc["x"] < V.W and 0 <= dc["y"] < V.H: m[dc["y"], dc["x"]] = True
    return m


def _house(d, h, u, P, roofs, theme):
    x, y, w, hh = h["x"], h["y"], h["w"], h["h"]
    roof = roofs[h["roof"] % len(roofs)]
    wall, wall_s = _hex(P["wall"]), _hex(P["wall_shade"])
    top, bot = y - .12, y + hh - .62
    d.rounded_rectangle((x * u, bot * u - u * .05, (x + w) * u, (y + hh) * u), radius=u * .1, fill=wall)
    d.rectangle((x * u, (y + hh - .22) * u, (x + w) * u, (y + hh) * u), fill=wall_s)
    # windows + door on the front wall
    for i in range(w):
        cx = (x + i + .5) * u
        if i == w // 2:
            d.rounded_rectangle((cx - u * .2, (y + hh - .62) * u + u * .08, cx + u * .2, (y + hh) * u), radius=u * .08, fill=_hex(P["wood_dark"]))
        else:
            d.rounded_rectangle((cx - u * .16, (y + hh - .5) * u, cx + u * .16, (y + hh - .22) * u), radius=u * .05, fill=_hex(P["window"]))
    rl = (x - .14) * u, top * u, (x + w + .14) * u, bot * u + u * .1
    shade = _lerp(roof, (0, 0, 0, 255), .22)
    light = _lerp(roof, (255, 255, 255, 255), .16)
    d.rounded_rectangle(rl, radius=u * .16, fill=shade)
    d.rounded_rectangle((rl[0], rl[1], rl[2], rl[1] + (rl[3] - rl[1]) * .56), radius=u * .16, fill=roof)
    d.rounded_rectangle((rl[0] + u * .05, rl[1] + u * .05, rl[2] - u * .05, rl[1] + (rl[3] - rl[1]) * .22), radius=u * .1, fill=light)
    cyr = rl[1] + (rl[3] - rl[1]) * .56
    d.line((rl[0] + u * .12, cyr, rl[2] - u * .12, cyr), fill=_lerp(roof, (0, 0, 0, 255), .35), width=max(1, int(u * .05)))
    n = int((rl[3] - rl[1]) / (u * .32))
    for i in range(1, n):
        yy = rl[1] + i * (rl[3] - rl[1]) / n
        d.line((rl[0] + u * .1, yy, rl[2] - u * .1, yy), fill=_lerp(roof, (0, 0, 0, 255), .1) + (), width=1)
    cx = (x + w * .75) * u
    d.rectangle((cx - u * .1, rl[1] - u * .08, cx + u * .1, rl[1] + u * .24), fill=_lerp(_hex(P["wall_shade"]), (0, 0, 0, 255), .2))
    if h.get("windmill"):
        mx, my = (x + w / 2) * u, (y + hh / 2 - .3) * u
        d.polygon([(mx - u * .55, my + u * .75), (mx + u * .55, my + u * .75), (mx + u * .32, my - u * .45), (mx - u * .32, my - u * .45)], fill=wall)
        d.polygon([(mx - u * .42, my - u * .4), (mx + u * .42, my - u * .4), (mx, my - u * .85)], fill=roof)
        d.ellipse((mx - u * .09, my - u * .5, mx + u * .09, my - u * .32), fill=_hex(P["wood_dark"]))


def _decor(d, o, u, P, roofs):
    t, x, y = o["type"], o["x"], o["y"]
    cx, cy = (x + .5) * u, (y + .5) * u
    u = u * (1.45 if t in ("workshop", "gatehouse") else 1.25)       # landmarks read larger than a grass cell
    if t == "well":
        d.ellipse((cx - u * .55, cy - u * .42, cx + u * .55, cy + u * .55), fill=_hex(P["rock"]))
        d.ellipse((cx - u * .4, cy - u * .3, cx + u * .4, cy + u * .36), fill=_hex(P["water"][1]))
        d.line((cx - u * .5, cy - u * .1, cx - u * .5, cy - u * .85), fill=_hex(P["wood_dark"]), width=max(2, int(u * .08)))
        d.line((cx + u * .5, cy - u * .1, cx + u * .5, cy - u * .85), fill=_hex(P["wood_dark"]), width=max(2, int(u * .08)))
        d.polygon([(cx - u * .7, cy - u * .8), (cx + u * .7, cy - u * .8), (cx, cy - u * 1.25)], fill=roofs[0])
    elif t == "market":
        for i in range(4):
            c = roofs[2] if i % 2 == 0 else (245, 240, 225, 255)
            d.rectangle((cx - u * .8 + i * u * .4, cy - u * .35, cx - u * .8 + (i + 1) * u * .4, cy + u * .05), fill=c)
        d.rectangle((cx - u * .8, cy + u * .05, cx + u * .8, cy + u * .55), fill=_hex(P["wood"]))
        for i in range(3):
            d.ellipse((cx - u * .55 + i * u * .45, cy + u * .12, cx - u * .3 + i * u * .45, cy + u * .36), fill=[roofs[0], roofs[3], roofs[2]][i])
    elif t == "lamp":
        d.line((cx, cy + u * .45, cx, cy - u * .55), fill=_hex(P["wood_dark"]), width=max(2, int(u * .09)))
        d.ellipse((cx - u * .16, cy - u * .8, cx + u * .16, cy - u * .46), fill=(255, 224, 140, 255))
    elif t == "workshop":
        d.rounded_rectangle((cx - u * .95, cy - u * .35, cx + u * .95, cy + u * .55), radius=u * .1, fill=_hex(P["wall"]))
        d.rounded_rectangle((cx - u * 1.1, cy - u * .85, cx + u * 1.1, cy - u * .18), radius=u * .14, fill=(226, 85, 45, 255))
        d.rectangle((cx - u * 1.05, cy - u * .85, cx + u * 1.05, cy - u * .6), fill=(240, 120, 70, 255))
        d.rounded_rectangle((cx - u * .2, cy + u * .05, cx + u * .2, cy + u * .55), radius=u * .06, fill=_hex(P["wood_dark"]))
        d.rectangle((cx + u * .4, cy - u * .05, cx + u * .75, cy + u * .2), fill=(70, 74, 82, 255))
        d.polygon([(cx + u * .35, cy + u * .2), (cx + u * .8, cy + u * .2), (cx + u * .7, cy + u * .32), (cx + u * .45, cy + u * .32)], fill=(70, 74, 82, 255))
    elif t == "gatehouse":
        d.rounded_rectangle((cx - u * .6, cy - u * .2, cx + u * .6, cy + u * .5), radius=u * .08, fill=_hex(P["wall"]))
        d.polygon([(cx - u * .75, cy - u * .15), (cx + u * .75, cy - u * .15), (cx, cy - u * .8)], fill=roofs[1])
        d.rounded_rectangle((cx - u * .13, cy + u * .1, cx + u * .13, cy + u * .5), radius=u * .05, fill=_hex(P["wood_dark"]))


def _festival(d, o, u, P):
    x, y = o
    cx, cy = (x + .5) * u, (y + .5) * u
    for r, c in ((u * 1.55, (255, 255, 255, 70)), (u * 1.2, (255, 215, 120, 90))):
        d.ellipse((cx - r, cy - r * .8, cx + r, cy + r * .8), fill=c)
    # two poles with bunting between them
    ax, bx = cx - u * 1.3, cx + u * 1.3
    for px in (ax, bx):
        d.line((px, cy + u * .3, px, cy - u * 1.1), fill=_hex(P["wood_dark"]), width=max(2, int(u * .09)))
    cols = [(226, 85, 45, 255), (245, 190, 60, 255), (60, 160, 140, 255), (110, 90, 180, 255)]
    n = 9
    pts = [(ax + (bx - ax) * i / n, cy - u * 1.05 + np.sin(np.pi * i / n) * u * .35) for i in range(n + 1)]
    d.line(pts, fill=(255, 255, 255, 220), width=max(1, int(u * .04)))
    for i in range(n):
        a, b = pts[i], pts[i + 1]
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        d.polygon([a, b, (mx, my + u * .3)], fill=cols[i % 4])


def _start(d, o, u, P):
    x, y = o
    cx, cy = (x + .5) * u, (y + .5) * u
    d.line((cx, cy + u * .4, cx, cy - u * .9), fill=_hex(P["wood_dark"]), width=max(2, int(u * .09)))
    d.polygon([(cx, cy - u * .9), (cx + u * .7, cy - u * .65), (cx, cy - u * .4)], fill=(61, 91, 217, 255))
