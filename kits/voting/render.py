"""Pictures of one election on the 2D world: the stage, the poster ("same voters, different winners") and the election-night film.

Everything is drawn with Pillow in the o5 'fog' look (paper background, soft tones, Figtree type), supersampled 2x for clean edges.
Frames are produced one at a time (``film_frames``) so a 30-second film never has to sit in memory.
"""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw

import libs_path  # noqa: F401
from kernel.world_electorate import INK, LINE, MUTED, PAPER, base_layer, render_image

from . import systems as S
from .explain import LETTERS, Showcase, rounds

CAND = ["#3A67A8", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#8a63d2", "#2a9d8f", "#c0392b", "#5E6881"]
GREY, SOFT = "#C3C9D6", "#E8EBF2"
MONO = "#9DAAC6"
FPS = 25


def _font(weight: int, px: int):
    try:
        from o5_studio import fonts
        return fonts.pil("Figtree", weight, int(px))
    except Exception:
        from PIL import ImageFont
        return ImageFont.load_default()


def _rgb(h: str):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def _mix(a: str, b: str, t: float) -> tuple:
    return tuple(int(round(x * (1 - t) + y * t)) for x, y in zip(_rgb(a), _rgb(b)))


def _wrap(d: ImageDraw.ImageDraw, text: str, font, width: int) -> list[str]:
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) <= width:
            cur = t
        else:
            lines.append(cur)
            cur = w
    return lines + [cur] if cur else lines


def _ease(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return 1 - (1 - t) ** 3


class Stage:
    """The world map with this election's voters and candidates, drawn for any state of the count."""

    def __init__(self, sc: Showcase, size: int = 640, shown: int = 520, labels: bool = False):
        self.sc, el = sc, sc.el
        self.ppm = max(4, int(size // el.width))
        self.W, self.H = int(el.width * self.ppm), int(el.height * self.ppm)
        if labels:
            self.base = render_image(el, self.ppm, labels=True, frame=False, mono=MONO)
        else:
            self.base = base_layer(el, self.ppm, mono=MONO)
        rng = np.random.default_rng(3)
        self.idx = rng.choice(len(sc.voters), min(shown, len(sc.voters)), replace=False)
        self.fav = sc.U.argmax(1)

    def xy(self, p) -> tuple[float, float]:
        return p[0] * self.ppm, p[1] * self.ppm

    def layer(self, choice=None, alive=None, winner: int = -1, finalists=(), ring: float = 0.0, halo=None, dots: bool = True) -> Image.Image:
        sc, k = self.sc, 2
        C = sc.C
        alive = np.ones(C, bool) if alive is None else alive
        im = self.base.resize((self.W * k, self.H * k), Image.BILINEAR).convert("RGBA")
        d = ImageDraw.Draw(im, "RGBA")
        if dots:
            for v in self.idx:
                c = -1 if choice is None else int(choice[v])
                col = _rgb(GREY) if c < 0 else _rgb(CAND[c % len(CAND)])
                x, y = self.xy(sc.voters[v])
                r = 3.0 * k
                d.ellipse([x * k - r, y * k - r, x * k + r, y * k + r], fill=col + (200 if c >= 0 else 150,))
        for c in range(C):
            x, y = self.xy(sc.cands[c])
            col = _rgb(CAND[c % len(CAND)]) if alive[c] else _rgb(GREY)
            r = 15 * k
            if c in finalists:
                d.ellipse([x * k - r - 7 * k, y * k - r - 7 * k, x * k + r + 7 * k, y * k + r + 7 * k], outline=col + (255,), width=3 * k)
            d.ellipse([x * k - r - 2 * k, y * k - r - 2 * k, x * k + r + 2 * k, y * k + r + 2 * k], fill=(255, 255, 255, 235))
            d.ellipse([x * k - r, y * k - r, x * k + r, y * k + r], fill=col + (255,))
            d.text((x * k, y * k - k), LETTERS[c], font=_font(700, 19 * k), fill=(255, 255, 255, 255), anchor="mm")
        if winner >= 0:
            x, y = self.xy(sc.cands[winner])
            rr = (24 + 14 * ring) * k
            d.ellipse([x * k - rr, y * k - rr, x * k + rr, y * k + rr], outline=_rgb(INK) + (int(255 * (1 - 0.6 * ring)),), width=3 * k)
        if halo is not None:
            x, y = self.xy(halo)
            d.ellipse([x * k - 26 * k, y * k - 26 * k, x * k + 26 * k, y * k + 26 * k], outline=_rgb("#12805C") + (255,), width=3 * k)
        return im.resize((self.W, self.H), Image.LANCZOS).convert("RGB")


def _pill(d, xy, text, font, fill, ink=INK, pad=12, h=34):
    w = d.textlength(text, font=font) + 2 * pad
    d.rounded_rectangle([xy[0], xy[1], xy[0] + w, xy[1] + h], radius=h / 2, fill=fill)
    d.text((xy[0] + pad, xy[1] + h / 2 + 1), text, font=font, fill=ink, anchor="lm")
    return w


# ---------------------------------------------------------------- poster
def poster(sc: Showcase, size=(1600, 900)) -> Image.Image:
    W, H = size
    img = Image.new("RGB", size, PAPER)
    d = ImageDraw.Draw(img)
    m = H - 80
    st = Stage(sc, size=m, shown=700)
    lay = st.layer(choice=st.fav, winner=-1)
    card = Image.new("RGB", (lay.width + 16, lay.height + 16), "white")
    card.paste(lay, (8, 8))
    mask = Image.new("L", card.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, card.width - 1, card.height - 1], radius=26, fill=255)
    img.paste(card, (40, 40), mask)
    x0 = 40 + card.width + 56
    d.text((x0, 62), "ONE ELECTION", font=_font(700, 20), fill=MUTED)
    d.text((x0, 92), "Same voters, different winners", font=_font(700, 44), fill=INK)
    sub = f"{len(sc.voters):,} voters, {sc.C} candidates, {len(S.SYSTEMS)} ways to count. Dots show each voter's favourite."
    for i, line in enumerate(_wrap(d, sub, _font(500, 22), W - x0 - 50)):
        d.text((x0, 156 + i * 30), line, font=_font(500, 22), fill=MUTED)
    by: dict[int, list[str]] = {}
    for s, c in sc.winners.items():
        by.setdefault(c, []).append(s)
    order = sorted(range(sc.C), key=lambda c: (-len(by.get(c, [])), c))
    y = 240
    fp = _font(600, 19)
    for c in order:
        names = by.get(c, [])
        col = CAND[c % len(CAND)]
        d.ellipse([x0, y, x0 + 52, y + 52], fill=col)
        d.text((x0 + 26, y + 27), LETTERS[c], font=_font(700, 26), fill="white", anchor="mm")
        tags = []
        if c == sc.best:
            tags.append(("Happiest electorate", "#E1F3EB"))
        if c == sc.cw:
            tags.append(("Condorcet winner", "#E4E8F0"))
        px = x0 + 72
        for t, f in tags:
            px += _pill(d, (px, y), t, _font(600, 17), f, "#12805C" if "Happiest" in t else "#3A67A8", h=28) + 8
        row = x0 + 72
        ry = y + (34 if tags else 8)
        if not names:
            d.text((row, ry + 4), "elected by no system", font=_font(500, 19), fill=MUTED)
        for n in names:
            w = d.textlength(S.SHORT[n], font=fp) + 26
            if row + w > W - 40:
                row, ry = x0 + 72, ry + 40
            row += _pill(d, (row, ry), S.SHORT[n], fp, _mix(col, "#FFFFFF", 0.82), INK, pad=13, h=34) + 8
        y = ry + 62
    d.text((x0, H - 56), f"{len(set(sc.winners.values()))} different winners from the same {len(sc.voters):,} ballots.", font=_font(500, 19), fill=MUTED)
    return img


# ---------------------------------------------------------------- film
def _bars(d, x, y, w, vals, maxv, alive, eliminated, winner, finalists, unit, t_elim, t_win, sc):
    f1, f2 = _font(700, 22), _font(600, 22)
    row = 62
    d.text((x, y - 34), unit.upper(), font=_font(700, 16), fill=MUTED)
    for c in range(sc.C):
        yy = y + c * row
        col = CAND[c % len(CAND)]
        out = (not alive[c]) and vals[c] < 0.5
        fillc = _mix(col, GREY, 1.0 if out else (t_elim if c == eliminated else 0.0))
        d.ellipse([x, yy, x + 42, yy + 42], fill=fillc)
        d.text((x + 21, yy + 22), LETTERS[c], font=_font(700, 21), fill="white", anchor="mm")
        bx, bw = x + 58, w - 58 - 96
        d.rounded_rectangle([bx, yy + 6, bx + bw, yy + 36], radius=15, fill=SOFT)
        L = max(0.0, vals[c] / maxv * bw) if maxv > 0 else 0
        if L > 2:
            d.rounded_rectangle([bx, yy + 6, bx + max(L, 30), yy + 36], radius=15, fill=fillc)
        lab = f"{vals[c]:,.0f}"
        d.text((bx + bw + 14, yy + 22), lab, font=f2 if not out else _font(500, 20), fill=INK if not out else MUTED, anchor="lm")
        if c == winner and t_win > 0:
            tx = bx + min(max(L, 30), bw) - 12
            d.text((bx + 16, yy + 21), "WINNER", font=_font(700, 15), fill=(255, 255, 255), anchor="lm") if L > 120 else None


def film_frames(sc: Showcase, fps: int = FPS, size=(1280, 720)):
    """Yield RGB frames: a title card, each system counting the same ballots, then the poster."""
    W, H = size
    stage = Stage(sc, size=592, shown=480)
    world = Stage(sc, size=592, shown=480, labels=True)
    f_title, f_sub, f_cap, f_chip = _font(700, 50), _font(500, 24), _font(500, 25), _font(600, 15)
    chapters = list(S.SYSTEMS)

    def frame(map_img, head=None, kicker="", caption="", bars=None, chapter=-1, fade=1.0):
        img = Image.new("RGB", size, PAPER)
        d = ImageDraw.Draw(img)
        card = Image.new("RGB", (map_img.width + 16, map_img.height + 16), "white")
        card.paste(map_img, (8, 8))
        mask = Image.new("L", card.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, card.width - 1, card.height - 1], radius=26, fill=255)
        img.paste(card, (40, (H - card.height) // 2), mask)
        x0 = 40 + card.width + 48
        tw = W - x0 - 44
        ink = _mix(PAPER, INK, fade)
        mut = _mix(PAPER, MUTED, fade)
        if kicker:
            d.text((x0, 52), kicker.upper(), font=_font(700, 18), fill=mut)
        if head:
            ly = 82
            for line in _wrap(d, head, f_title, tw):
                d.text((x0, ly), line, font=f_title, fill=ink)
                ly += 58
            cy = ly + 8
        else:
            cy = 90
        for line in _wrap(d, caption, f_cap, tw):
            d.text((x0, cy), line, font=f_cap, fill=mut)
            cy += 34
        if bars:
            bars(d, x0, max(cy + 56, 292), tw)
        if chapter >= 0:
            px = x0
            for i, n in enumerate(chapters):
                lab = S.SHORT[n]
                w = d.textlength(lab, font=f_chip) + 22
                on = i == chapter
                d.rounded_rectangle([px, H - 62, px + w, H - 36], radius=13, fill=INK if on else SOFT)
                d.text((px + 11, H - 49), lab, font=f_chip, fill="white" if on else MUTED, anchor="lm")
                px += w + 6
        return np.asarray(img)

    blank = stage.layer(choice=None)
    # title card
    sub = f"One electorate of {len(sc.voters):,} voters. {sc.C} candidates. {len(S.SYSTEMS)} ways to count the same votes."
    wl = world.layer(choice=None, dots=False)
    for i in range(int(3.0 * fps)):
        yield frame(wl, "Which voting system is best?", "A simulation on a 2D political world", sub, fade=_ease(i / 18))
    prev_layer = blank
    for ci, system in enumerate(chapters):
        rs = rounds(sc, system)
        prev_vals = np.zeros(sc.C)
        prev_alive = np.ones(sc.C, bool)
        for ri, r in enumerate(rs):
            layer = stage.layer(choice=r.choice, alive=r.alive, finalists=r.finalists)
            maxv = max(float(r.values.max()), 1.0) * 1.04
            nt, nh = 14, 28 if ri < len(rs) - 1 else 40
            for i in range(nt + nh):
                t = _ease(i / nt)
                vals = prev_vals + (r.values - prev_vals) * t
                m = Image.blend(prev_layer, layer, t) if i < nt else layer
                t_elim = _ease((i - nt) / 10) if r.eliminated >= 0 else 0.0
                t_win = _ease((i - nt) / 10) if r.winner >= 0 else 0.0
                if r.winner >= 0 and i >= nt:
                    ring = 0.5 - 0.5 * np.cos((i - nt) / 12 * np.pi)
                    m = stage.layer(choice=r.choice, alive=r.alive, winner=r.winner, finalists=r.finalists, ring=ring) if i % 2 == 0 or i == nt else m
                    layer_w = m
                else:
                    layer_w = m
                yield frame(layer_w, S.LABELS[system], f"{ci + 1} of {len(chapters)}  ·  {S.FAMILY[system]}", r.title + ". " + r.caption if i >= nt else r.title,
                            lambda d, x, y, w, vals=vals, r=r, t_elim=t_elim, t_win=t_win: _bars(d, x, y, w, vals, maxv, r.alive, r.eliminated, r.winner, r.finalists, r.unit, t_elim, t_win, sc),
                            chapter=ci)
            prev_layer, prev_vals = layer, r.values.copy()
            prev_alive = r.alive
        prev_layer = blank
    post = poster(sc, size).resize(size, Image.LANCZOS)
    solid = np.asarray(post)
    for i in range(int(5.5 * fps)):
        a = _ease(i / 14)
        yield np.asarray(Image.blend(Image.new("RGB", size, PAPER), post, a)) if i < 15 else solid
