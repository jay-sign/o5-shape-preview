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
    from pathlib import Path
    w_num = {"Regular": 400, "Medium": 500, "SemiBold": 600, "Bold": 700}.get(weight, 500)
    fam = "GeistMono" if mono else "Figtree"
    # 1. Bundled o5_studio typography works identically on Windows, macOS, Linux, and compiled bundles
    here = Path(__file__).resolve()
    candidates = [
        here.parents[2] / "o5_studio" / "o5_studio" / "assets" / "fonts" / f"{fam}-{w_num}.ttf",
        here.parents[2] / "o5_studio" / "o5_studio" / "assets" / "fonts" / f"{fam}-500.ttf",
        here.parents[3] / "tools" / "artifacts" / "assets" / "fonts" / f"{fam}-{w_num}.ttf",
    ]
    for cand in candidates:
        if cand.is_file():
            try:
                return ImageFont.truetype(str(cand), px)
            except OSError:
                pass
    try:
        import matplotlib
        ttf = Path(matplotlib.get_data_path()) / "fonts" / "ttf" / ("DejaVuSansMono.ttf" if mono else "DejaVuSans.ttf")
        if ttf.is_file():
            return ImageFont.truetype(str(ttf), px)
    except Exception:
        pass
    # 2. System font fallback across Linux, macOS, and Windows
    names = (["DejaVuSansMono", "LiberationMono-Regular", "consola", "cour"]
             if mono else [f"Inter-{weight}", "Inter-Regular", "LiberationSans-Regular", "DejaVuSans", "segoeui", "arial"])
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


get_font = _font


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


def _build_world_backdrop(sim: Sim, s: int, ss: int, W: int, H: int, M: int, head: int, foot: int,
                          theme_name: str, labels: bool, tk: Optional[dict] = None) -> Image.Image:
    """Render paper, floor zones, labels, and solid objects once per unique world-grid state."""
    tk = tk or theme.tokens(theme_name)
    tk_key = (tk.get("bg"), tk.get("paper"), tk.get("wall"), tk.get("ink"), tk.get("mute"))
    cache = sim.__dict__.setdefault("_backdrop_cache", {})
    key = (s, ss, theme_name, labels, head, foot, tk_key, sim.floor.tobytes(), sim.obj.tobytes())
    cached = cache.get(key)
    if cached is not None:
        return cached.copy()

    w = sim.world
    img = Image.new("RGBA", (W * s + 2 * M, H * s + head + foot), _rgba(tk["bg"]))
    ox, oy = M, head
    d = ImageDraw.Draw(img)
    mats = {m.id: m for m in w.materials}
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
                    od.line(line, fill=_rgba(col, 0.55), width=ss)
    img = Image.alpha_composite(img, ov)
    d = ImageDraw.Draw(img)
    ob = sim.obj.reshape(H, W)
    solid_mask = np.zeros((H, W), bool)
    for m in w.materials:
        if m.solid:
            solid_mask |= (ob == m.id)
    if labels:
        for mid in np.unique(fl[fl > 0]):
            comp = max(_components(fl == mid), key=len)
            cy, cx = comp.mean(0)
            col = theme.material_color(mats[int(mid)], tk)
            txt = mats[int(mid)].name.upper()
            f = _font(int(s * 0.34), "SemiBold")
            tw = d.textlength(txt, font=f) + len(txt) * s * 0.03
            # Measure unobstructed horizontal span around zone center so labels never clip into narrow corridor walls
            ry = max(0, min(H - 1, int(round(cy))))
            rx = max(0, min(W - 1, int(round(cx))))
            lx = rx
            while lx > 0 and not solid_mask[ry, lx - 1]:
                lx -= 1
            ux = rx
            while ux + 1 < W and not solid_mask[ry, ux + 1]:
                ux += 1
            open_half = min(rx - lx + 0.5, ux - rx + 0.5) * s
            if tw * 0.5 > open_half * 0.92 and len(comp) < 4:
                continue
            x = ox + (cx + .5) * s - tw / 2
            for ch in txt:
                d.text((x, oy + (cy + .5) * s - s * 0.2), ch, font=f, fill=_rgba(theme.mix(col, tk["ink"], 0.25), 0.8))
                x += d.textlength(ch, font=f) + s * 0.03

    # --- solids: merged ink shapes, only convex corners are rounded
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
    if len(cache) > 8:
        cache.clear()
    cache[key] = img
    return img.copy()


def render_sim(sim: Sim, path: Optional[str] = None, *, scale: int = 24, theme_name: str = "light",
               theme_overrides: Optional[dict] = None, highlight: bool = False, title: Optional[str] = None,
               subtitle: Optional[str] = None, legend: bool = True, labels: bool = True,
               trails: Optional[np.ndarray] = None, supersample: int = SS) -> Image.Image:
    """Draw the current state of ``sim``.

    ``highlight``       rings agents that currently satisfy their species' requirements.
    ``labels``          names floor zones in small caps.
    ``trails``          is a (K, n, 2) array of recent positions.
    ``theme_overrides`` optional dict overriding palette keys like ``bg``, ``paper``, ``wall``, ``ink``.
    """
    ss = max(1, int(supersample))
    tk = theme.tokens(theme_name, overrides=theme_overrides)
    w = sim.world
    s = scale * ss
    W, H = sim.W, sim.H
    M = int(1.0 * s)
    head = int(2.0 * s) if (title or subtitle) else int(0.2 * s)
    foot = int(2.0 * s) if legend else int(0.2 * s)
    img = _build_world_backdrop(sim, s, ss, W, H, M, head, foot, str(theme_name), labels, tk=tk)
    ox, oy = M, head
    d = ImageDraw.Draw(img)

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

    img = img.resize((img.width // ss, img.height // ss), Image.LANCZOS).convert("RGB")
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


def _resolve_steps_and_every(sim: Sim, steps: Optional[int], every: Optional[int], target_frames: int = 160) -> tuple[int, int]:
    """Resolve full scenario horizon and adaptive frame stride so long episodes stay smooth and fast."""
    if steps is None:
        steps = sim.max_steps if (not sim.open_cfg and 0 < sim.max_steps < 10_000) else 300
    steps = max(1, int(steps))
    if every is None:
        every = max(1, (steps + max(1, target_frames) - 1) // max(1, target_frames))
    return steps, max(1, int(every))


def _episodic_settled(sim: Sim) -> bool:
    """True when at least 85% of alive agents in requirement-bearing species currently satisfy their requirements."""
    if sim.open_cfg:
        return False
    req_species = [sp for sp in sim.world.species_list if sp.requirements]
    if not req_species:
        return False
    total_alive, total_ok = 0, 0
    for sp in req_species:
        j = sim.judge(sp)
        idx = j["idx"]
        if len(idx) == 0:
            continue
        alive = sim.alive[idx]
        n_alive = int(alive.sum())
        if n_alive == 0:
            continue
        total_alive += n_alive
        total_ok += int((j["ok"] & alive).sum())
    return total_alive > 0 and (total_ok / total_alive) >= 0.85


def _step_and_capture(sim: Sim, *, steps: Optional[int] = None, every: Optional[int] = None,
                      trail: int = 8, scale: int = 16, settle_hold: int = 18, **kw) -> list[Image.Image]:
    """Run `sim` across its full horizon (stopping briefly after episodic goal settle) and render PIL RGB frames."""
    total_steps, stride = _resolve_steps_and_every(sim, steps, every)
    frames, hist = [], []
    settled_streak = 0
    for t in range(total_steps):
        sim.step()
        hist.append(np.stack([sim.x[:sim.n], sim.y[:sim.n]], 1).copy())
        hist = hist[-(trail * stride + 1):]
        is_last = (t == total_steps - 1)
        if _episodic_settled(sim):
            settled_streak += 1
        else:
            settled_streak = 0
        done_settled = settled_streak >= settle_hold
        if t % stride == 0 or is_last or done_settled:
            tr = None
            if trail and len(hist) > 1:
                m = min(len(h) for h in hist)
                tr = np.stack([h[:m] for h in hist[::stride]])
            im = render_sim(sim, scale=scale, trails=tr, supersample=2, **kw)
            # H.264 yuv420p requires even width and height
            ew, eh = (im.width // 2) * 2, (im.height // 2) * 2
            if (ew, eh) != im.size and ew > 0 and eh > 0:
                im = im.crop((0, 0, ew, eh))
            frames.append(im)
        if done_settled:
            break
    if not frames:
        im = render_sim(sim, scale=scale, supersample=2, **kw)
        ew, eh = (im.width // 2) * 2, (im.height // 2) * 2
        if (ew, eh) != im.size and ew > 0 and eh > 0:
            im = im.crop((0, 0, ew, eh))
        frames.append(im)
    return frames


def render_sim_frames(sim: Sim, *, steps: Optional[int] = None, every: Optional[int] = None,
                      scale: int = 16, trail: int = 8, **kw) -> list[np.ndarray]:
    """Step ``sim`` and return even-sized RGB numpy frames ready for MP4 video encoding."""
    return [np.asarray(im) for im in _step_and_capture(sim, steps=steps, every=every, trail=trail, scale=scale, **kw)]


def record_mp4(sim: Sim, path: str, *, steps: Optional[int] = None, every: Optional[int] = None,
               fps: int = 24, scale: int = 16, trail: int = 8, **kw) -> str:
    """Step ``sim`` across its full horizon and write a smooth H.264 MP4 video."""
    import imageio
    frames = render_sim_frames(sim, steps=steps, every=every, scale=scale, trail=trail, **kw)
    try:
        imageio.mimsave(path, frames, fps=fps, macro_block_size=1, quality=8, pixelformat="yuv420p",
                        ffmpeg_params=["-movflags", "+faststart"])
    except TypeError:
        imageio.mimsave(path, frames, fps=fps, macro_block_size=1, quality=8)
    return path


def record_gif(sim: Sim, path: str, *, steps: Optional[int] = None, every: Optional[int] = None, fps: int = 24,
               scale: int = 16, trail: int = 8, **kw) -> str:
    """Step ``sim`` and save an animated GIF, with short fading trails (``trail=0`` turns them off)."""
    pil_frames = _step_and_capture(sim, steps=steps, every=every, trail=trail, scale=scale, **kw)
    pal_frames = [im.convert("P", palette=Image.ADAPTIVE, colors=160, dither=Image.NONE) for im in pil_frames]
    pal_frames[0].save(path, save_all=True, append_images=pal_frames[1:], duration=int(1000 / max(1, fps)), loop=0, optimize=True)
    return path
