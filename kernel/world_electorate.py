"""A 2D world for questions about collective choice: a political landscape.

The plane is ``width`` x ``height`` metres (1 m = one unit of political distance). Position is opinion: x runs from economic
left to right, y from authoritarian (top, as in the image) to libertarian (bottom). The people who live there are **blocs**,
Gaussian clouds of voters, each with a name, a share of the electorate, a centre, a spread and a tilt (``rho``).

``world_2d.generate("electorate", seed)`` makes a seeded country; ``render_image`` and ``svg`` draw it as a soft topographic
map (density bands in the bloc colours); the blocs travel in ``world.json`` as entity tags so any workflow can read them
back with ``electorate_from_manifest``. Pure numpy and Pillow, no engine.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

PALETTE = ["#3A67A8", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#7C8DA6", "#008300", "#8a63d2"]
INK, MUTED, PAPER, LINE = "#10131A", "#5E6881", "#F7F8FB", "#DCE1EB"
PX_PER_M = 24


@dataclass(frozen=True)
class Bloc:
    name: str
    share: float
    mu: tuple[float, float]
    sigma: tuple[float, float]
    rho: float = 0.0


@dataclass
class Electorate:
    name: str
    blocs: list[Bloc]
    width: float = 40.0
    height: float = 40.0
    label: str = ""
    blurb: str = ""

    def arrays(self) -> tuple[np.ndarray, ...]:
        sh = np.array([b.share for b in self.blocs], float)
        return (sh / sh.sum(), np.array([b.mu for b in self.blocs], float), np.array([b.sigma for b in self.blocs], float),
                np.array([b.rho for b in self.blocs], float))

    def to_dict(self) -> dict:
        return {"name": self.name, "label": self.label, "blurb": self.blurb, "width": self.width, "height": self.height,
                "blocs": [{"name": b.name, "share": b.share, "mu": list(b.mu), "sigma": list(b.sigma), "rho": b.rho} for b in self.blocs]}

    @classmethod
    def from_dict(cls, d: dict, width: float | None = None, height: float | None = None, name: str | None = None) -> "Electorate":
        blocs = [Bloc(str(b["name"]), float(b["share"]), tuple(map(float, b["mu"])), tuple(map(float, b["sigma"])), float(b.get("rho", 0.0)))
                 for b in d["blocs"]]
        if not blocs or any(b.share <= 0 for b in blocs):
            raise ValueError("an electorate needs at least one bloc, each with a positive share")
        return cls(name or d.get("name", "electorate"), blocs, float(width or d.get("width", 40.0)), float(height or d.get("height", 40.0)),
                   d.get("label", ""), d.get("blurb", ""))

    @property
    def scale(self) -> float:
        """Root-mean-square radius of the voters around their centre: one number for 'how wide is this society'."""
        sh, mu, sg, _ = self.arrays()
        c = (sh[:, None] * mu).sum(0)
        var = (sh * ((mu - c) ** 2).sum(1)).sum() + (sh * (sg ** 2).sum(1)).sum()
        return float(np.sqrt(var))


def density(el: Electorate, nx: int = 160, ny: int | None = None) -> np.ndarray:
    """Voter density on a grid covering the world (rows = y, cols = x), normalised to a maximum of 1."""
    ny = ny or int(round(nx * el.height / el.width))
    xs = (np.arange(nx) + 0.5) * el.width / nx
    ys = (np.arange(ny) + 0.5) * el.height / ny
    X, Y = np.meshgrid(xs, ys)
    sh, mu, sg, rho = el.arrays()
    g = np.zeros_like(X)
    for w, m, s, r in zip(sh, mu, sg, rho):
        zx, zy = (X - m[0]) / s[0], (Y - m[1]) / s[1]
        q = (zx * zx - 2 * r * zx * zy + zy * zy) / (1 - r * r)
        g += w / (2 * np.pi * s[0] * s[1] * np.sqrt(1 - r * r)) * np.exp(-0.5 * q)
    return g / g.max()


def region_name(x: float, y: float, width: float, height: float) -> str:
    """A plain name for where a point sits on the plane (used to name blocs of a generated world)."""
    fx, fy = x / width - 0.5, y / height - 0.5
    if abs(fx) < 0.12 and abs(fy) < 0.12:
        return "Centrists"
    a = "Left" if fx < -0.12 else "Right" if fx > 0.12 else ""
    b = "Authoritarian" if fy < -0.12 else "Libertarian" if fy > 0.12 else ""
    return f"{a} {b}".strip() if not (a and b) else f"{a}-{b}"


def random_electorate(seed: int, width: float = 40.0, height: float = 40.0) -> Electorate:
    """A seeded country: 3 to 5 blocs, well separated, with different sizes, spreads and tilts."""
    rng = np.random.default_rng(int(seed))
    k = int(rng.integers(3, 6))
    pts: list[tuple[float, float]] = []
    tries = 0
    while len(pts) < k and tries < 400:
        tries += 1
        p = (float(rng.uniform(0.15, 0.85) * width), float(rng.uniform(0.15, 0.85) * height))
        if all(np.hypot(p[0] - q[0], p[1] - q[1]) > 0.22 * width for q in pts):
            pts.append(p)
    k = len(pts)
    shares = rng.dirichlet(np.full(k, 3.0))
    shares = np.clip(shares, 0.08, None)
    shares /= shares.sum()
    blocs, used = [], {}
    for p, s in zip(pts, shares):
        nm = region_name(p[0], p[1], width, height)
        used[nm] = used.get(nm, 0) + 1
        nm = nm if used[nm] == 1 else f"{nm} {used[nm]}"
        sx, sy = rng.uniform(0.06, 0.14) * width, rng.uniform(0.06, 0.14) * height
        blocs.append(Bloc(nm, round(float(s), 4), (round(p[0], 2), round(p[1], 2)), (round(float(sx), 2), round(float(sy), 2)),
                          round(float(rng.uniform(-0.45, 0.45)), 2)))
    return Electorate(f"country_{int(seed)}", blocs, float(width), float(height), label=f"Country {int(seed)}",
                      blurb=f"{k} voting blocs on a {width:g} x {height:g} political plane.")


# ---------------------------------------------------------------- drawing
def _rgb(h: str) -> np.ndarray:
    return np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], float)


def bloc_colour(i: int) -> str:
    return PALETTE[i % len(PALETTE)]


def _font(weight: int, px: int):
    from PIL import ImageFont
    try:
        import libs_path  # noqa: F401
        from o5_studio import fonts
        return fonts.pil("Figtree", weight, px)
    except Exception:
        return ImageFont.load_default()


def _fields(el: Electorate, nx: int, ny: int) -> np.ndarray:
    """Per-bloc density, share-weighted, ``(blocs, ny, nx)``; each bloc is scaled so its own peak is comparable."""
    xs = (np.arange(nx) + 0.5) * el.width / nx
    ys = (np.arange(ny) + 0.5) * el.height / ny
    X, Y = np.meshgrid(xs, ys)
    sh, mu, sg, rho = el.arrays()
    out = []
    for w, m, s, r in zip(sh, mu, sg, rho):
        zx, zy = (X - m[0]) / s[0], (Y - m[1]) / s[1]
        q = (zx * zx - 2 * r * zx * zy + zy * zy) / (1 - r * r)
        out.append(w / (s[0] * s[1] * np.sqrt(1 - r * r)) * np.exp(-0.5 * q))
    f = np.stack(out)
    return f / f.sum(0).max()


def base_layer(el: Electorate, px_per_m: int = PX_PER_M, supersample: int = 2, mono: str | None = None):
    """The map without labels, as an RGB float array ``(h, w, 3)`` in 0..255 (already downsampled)."""
    s = px_per_m * supersample
    nx, ny = int(el.width * s), int(el.height * s)
    cx, cy = max(2, nx // 6), max(2, ny // 6)
    f = _fields(el, cx, cy)                                   # smooth fields on a coarse grid, then upsample: free anti-aliasing
    from PIL import Image
    up = lambda a: np.asarray(Image.fromarray(a.astype(np.float32), mode="F").resize((nx, ny), Image.BICUBIC))
    D = np.stack([np.clip(up(x), 0, None) for x in f])
    tot = D.sum(0)
    dens = np.clip(tot, 0, 1)
    cols = np.stack([_rgb(bloc_colour(i)) for i in range(len(D))])               # (B,3)
    mix = (D[..., None] * cols[:, None, None, :]).sum(0) / np.maximum(tot[..., None], 1e-9)
    if mono:                                                  # one calm tint, so things drawn on top (candidates, voters) carry the colour
        mix = np.broadcast_to(_rgb(mono), mix.shape)
    bands = 9
    level = np.floor(np.clip(dens, 0, 0.999) ** 0.6 * bands)
    alpha = (0.06 + 0.78 * (level / bands)) * (dens > 0.015)
    paper = np.broadcast_to(_rgb(PAPER), (ny, nx, 3)).copy()
    # a quiet dot grid every 5 m
    img = paper * (1 - alpha[..., None]) + mix * alpha[..., None]
    # band edges as thin darker lines
    edge = (np.abs(np.diff(level, axis=0, prepend=level[:1])) + np.abs(np.diff(level, axis=1, prepend=level[:, :1]))) > 0
    edge &= level > 0
    img = np.where(edge[..., None], img * 0.88 + _rgb(INK) * 0.04, img)
    for ix in range(5, int(el.width), 5):
        for iy in range(5, int(el.height), 5):
            x0, y0 = ix * s, iy * s
            img[max(0, y0 - 1):y0 + 2, max(0, x0 - 1):x0 + 2] = img[max(0, y0 - 1):y0 + 2, max(0, x0 - 1):x0 + 2] * 0.88 + _rgb(MUTED) * 0.12
    small = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).resize((int(el.width * px_per_m), int(el.height * px_per_m)), Image.LANCZOS)
    return small


def render_image(el: Electorate, px_per_m: int = PX_PER_M, labels: bool = True, frame: bool = True, mono: str | None = None):
    """The world as a PIL image: topographic voter density, bloc names, axis labels."""
    from PIL import ImageDraw
    img = base_layer(el, px_per_m, mono=mono)
    d = ImageDraw.Draw(img, "RGBA")
    W, H = img.size
    if labels:
        sh, mu, sg, _ = el.arrays()
        f1, f2 = _font(700, int(px_per_m * 0.62)), _font(500, int(px_per_m * 0.46))
        shown: list[Bloc] = []
        for i, b in sorted(enumerate(el.blocs), key=lambda t: -t[1].share):
            if any(np.hypot(b.mu[0] - o.mu[0], b.mu[1] - o.mu[1]) < 0.16 * el.width for o in shown):
                continue                                          # one label per cluster: the biggest bloc names it
            shown.append(b)
            x, y = b.mu[0] * px_per_m, b.mu[1] * px_per_m
            t1, t2 = b.name, f"{sh[i] * 100:.0f}% of voters"
            w1, w2 = d.textlength(t1, font=f1), d.textlength(t2, font=f2)
            box = [x - max(w1, w2) / 2 - 10, y - px_per_m * 0.62, x + max(w1, w2) / 2 + 10, y + px_per_m * 0.62]
            d.rounded_rectangle(box, radius=px_per_m * 0.42, fill=(255, 255, 255, 214), outline=(220, 225, 235, 255))
            d.text((x, y - px_per_m * 0.2), t1, font=f1, fill=INK, anchor="mm")
            d.text((x, y + px_per_m * 0.26), t2, font=f2, fill=MUTED, anchor="mm")
        fa = _font(600, int(px_per_m * 0.42))
        pad = px_per_m * 0.5
        d.text((pad, H - pad), "LEFT", font=fa, fill=MUTED, anchor="lm")
        d.text((W / 2, H - pad), "ECONOMIC AXIS", font=fa, fill=MUTED, anchor="mm")
        d.text((W - pad, H - pad), "RIGHT", font=fa, fill=MUTED, anchor="rm")
        d.text((W - pad, pad), "AUTHORITARIAN", font=fa, fill=MUTED, anchor="ra")
        d.text((W - pad, H - pad * 2.4), "LIBERTARIAN", font=fa, fill=MUTED, anchor="rb")
    if frame:
        d.rounded_rectangle([0, 0, W - 1, H - 1], radius=px_per_m * 0.5, outline=LINE, width=2)
    return img


def svg(el: Electorate, px_per_m: int = 16) -> str:
    W, H = el.width, el.height
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W:g} {H:g}" width="{W * px_per_m:g}" height="{H * px_per_m:g}">',
           f'<rect id="plane" data-role="ground" width="{W:g}" height="{H:g}" fill="{PAPER}"/>']
    for i, b in enumerate(el.blocs):
        c = bloc_colour(i)
        for k, (r, a) in enumerate(((2.3, 0.10), (1.7, 0.16), (1.15, 0.26), (0.6, 0.38))):
            out.append(f'<ellipse data-role="bloc" data-bloc="{b.name}" cx="{b.mu[0]:g}" cy="{b.mu[1]:g}" rx="{b.sigma[0] * r:.2f}" '
                       f'ry="{b.sigma[1] * r:.2f}" transform="rotate({np.degrees(np.arctan(b.rho)) * 0.5:.1f} {b.mu[0]:g} {b.mu[1]:g})" fill="{c}" fill-opacity="{a}"/>')
        out.append(f'<text x="{b.mu[0]:g}" y="{b.mu[1]:g}" font-size="1.1" text-anchor="middle" fill="{INK}" font-family="Figtree, sans-serif" font-weight="600">{b.name}</text>')
    out.append("</svg>")
    return "\n".join(out)


# ---------------------------------------------------------------- manifest round-trip
def entity_tags(b: Bloc, share: float) -> list[str]:
    return [f"share={share:.4f}", f"mu={b.mu[0]:g},{b.mu[1]:g}", f"sigma={b.sigma[0]:g},{b.sigma[1]:g}", f"rho={b.rho:g}"]


def electorate_from_manifest(manifest, name: str | None = None) -> Electorate | None:
    """The electorate stored in a ``world.json`` (entities with role 'bloc'), or None when the world has none."""
    blocs = []
    for e in manifest.entities:
        if e.role != "bloc":
            continue
        t = dict(x.split("=", 1) for x in e.tags if "=" in x)
        try:
            blocs.append(Bloc(e.id, float(t["share"]), tuple(map(float, t["mu"].split(","))), tuple(map(float, t["sigma"].split(","))), float(t.get("rho", 0))))
        except (KeyError, ValueError):
            return None
    if not blocs:
        return None
    b = manifest.bounds or {"max": [40.0, 40.0]}
    return Electorate(name or manifest.name, blocs, float(b["max"][0]), float(b["max"][1]), label=manifest.name, blurb=manifest.description)
