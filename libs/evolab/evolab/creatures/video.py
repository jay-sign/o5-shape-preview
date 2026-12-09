"""Pillow renderer for soft-body creature rollouts: paper background, fine ground line, contour strata, ink captions.
Frames are piped straight into ffmpeg, so there are no temporary images."""
from __future__ import annotations

import glob
import os
import subprocess
import tempfile
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .. import audio as _audio

PAPER = dict(bg0=(249, 246, 237), bg1=(233, 228, 214), ink=(30, 28, 24), mute=(112, 108, 96), faint=(176, 170, 154),
             gel=(122, 150, 172), bone=(210, 196, 164), muscle0=(236, 214, 202), muscle1=(192, 82, 56), ground=(30, 28, 24), flag=(192, 82, 56))
INK = dict(bg0=(22, 24, 28), bg1=(14, 16, 19), ink=(235, 232, 223), mute=(150, 147, 138), faint=(70, 74, 80),
           gel=(110, 140, 168), bone=(214, 202, 172), muscle0=(80, 52, 44), muscle1=(236, 124, 82), ground=(235, 232, 223), flag=(236, 124, 82))


@lru_cache(maxsize=64)
def font(px: int, kind: str = "serif") -> ImageFont.FreeTypeFont:
    try:
        import libs_path  # noqa: F401
        from o5_studio import fonts as o5_fonts
        fam, wt = {"serif": ("Outfit", 600), "italic": ("Outfit", 400), "mono": ("JetBrainsMono", 400)}[kind]
        return o5_fonts.pil(fam, wt, int(round(px)))
    except Exception:
        try:
            from ..render import get_font
            return get_font(int(round(px)))
        except Exception:
            return ImageFont.load_default()


class Panel:
    """One stage: a ground and one or more rollouts running on it, drawn together. ``labels`` name each creature."""

    def __init__(self, rollouts, labels=None, title: str = "", subtitle: str = "", highlight: int | None = None, ghost: float = 0.5, follow: str = "each"):
        self.rollouts = rollouts
        self.labels = labels or [""] * len(rollouts)
        self.title, self.subtitle = title, subtitle
        self.highlight = highlight
        self.ghost = ghost
        self.cam = None
        self.cams_y = None
        self.follow = follow      # "each": every lane follows its own creature; "leader": one shared camera


def _lerp(a, b, t):
    return tuple(int(round(x + (y - x) * t)) for x, y in zip(a, b))


def _bg(w, h, pal):
    g = np.linspace(0, 1, h)[:, None, None]
    a, b = np.array(pal["bg0"], float), np.array(pal["bg1"], float)
    img = (a * (1 - g) + b * g) * np.ones((h, w, 3))
    return Image.fromarray(img.astype(np.uint8), "RGB")


def _com_x(fr):
    return float(np.mean(fr[0::2]))


def _frame_of(r, k):
    fr = r["frames"]
    return fr[min(k, len(fr) - 1)]


def _draw_panel(img: Image.Image, box, panel: Panel, k: int, pal, S: int, fps: float):
    """Draw one panel: the title, then one lane per creature. All lanes share a horizontal camera that follows the leader."""
    x0, y0, x1, y1 = [int(v * S) for v in box]
    W, H = x1 - x0, y1 - y0
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer, "RGBA")
    rolls = panel.rollouts
    n = len(rolls)
    gx = [np.array(r["ground"]["x"]) for r in rolls]
    gh = [np.array(r["ground"]["h"]) for r in rolls]
    coms = [_com_x(_frame_of(r, k)) for r in rolls]
    lead = int(np.argmax(coms))
    if not isinstance(panel.cam, list):
        panel.cam = [None] * n
    head = (74 * S) if (panel.title or panel.subtitle) else 0
    lane_h = (H - head) / n
    ppu = min(lane_h / 6.4, W / 17)
    if panel.cams_y is None:
        panel.cams_y = [None] * n
    colx = W * 0.40
    for i, r in enumerate(rolls):
        tgt = coms[i] + 1.5 if panel.follow == "each" else max(coms) + 1.5
        panel.cam[i] = tgt if panel.cam[i] is None else panel.cam[i] + (tgt - panel.cam[i]) * 0.08
        sx = lambda x, cam=panel.cam[i]: colx + (x - cam) * ppu
        top, bot = head + i * lane_h, head + (i + 1) * lane_h
        fr = _frame_of(r, k)
        cy = float(np.interp(coms[i], gx[i], gh[i]))
        panel.cams_y[i] = cy if panel.cams_y[i] is None else panel.cams_y[i] + (cy - panel.cams_y[i]) * 0.06
        base = bot - 0.26 * lane_h
        sy = lambda y, base=base, cyy=panel.cams_y[i]: base - (y - cyy) * ppu
        xs = np.linspace(panel.cam[i] - colx / ppu - 1, panel.cam[i] + (W - colx) / ppu + 1, 140)
        hs = np.interp(xs, gx[i], gh[i])
        for dy, a in [(0, 20), (0.45, 14), (1.0, 9), (1.8, 5)]:
            d.polygon([(sx(x), min(bot, sy(h - dy))) for x, h in zip(xs, hs)] + [(sx(xs[-1]), bot), (sx(xs[0]), bot)], fill=pal["ground"] + (a,))
        d.line([(sx(x), sy(h)) for x, h in zip(xs, hs)], fill=pal["ground"] + (255,), width=max(2, int(1.8 * S)), joint="curve")
        if i:
            d.line([(0, top), (W, top)], fill=pal["faint"] + (120,), width=max(1, S // 2 or 1))
        # metre ticks on the first lane only
        if True:
            x0r = r["x0"]
            for q in range(int((xs[0] - x0r) // 5), int((xs[-1] - x0r) // 5) + 2):
                m = x0r + 5 * q
                if m < gx[i][0] or m > gx[i][-1]:
                    continue
                hh = float(np.interp(m, gx[i], gh[i]))
                d.line([(sx(m), sy(hh) + 5 * S), (sx(m), sy(hh) + 11 * S)], fill=pal["mute"] + (200,), width=max(1, S))
                d.text((sx(m), sy(hh) + 13 * S), f"{5 * q}", font=font(11 * S, "mono"), fill=pal["mute"] + (255,), anchor="mt")
        if r["goal"] == "reach" and r.get("tx"):
            fx = r["tx"][min(k, len(r["tx"]) - 1)]
            hh = float(np.interp(fx, gx[i], gh[i]))
            d.line([(sx(fx), sy(hh)), (sx(fx), sy(hh + 1.7))], fill=pal["ink"] + (255,), width=max(2, int(1.6 * S)))
            d.polygon([(sx(fx), sy(hh + 1.7)), (sx(fx) + 24 * S, sy(hh + 1.45)), (sx(fx), sy(hh + 1.2))], fill=pal["flag"] + (255,))
        f0 = r["frames"][0]
        for c in r["cells"]:
            ids = c["n"]
            pts = [(sx(fr[2 * j]), sy(fr[2 * j + 1])) for j in ids]
            if c["ty"] == 3:
                top0 = np.hypot(f0[2 * ids[2]] - f0[2 * ids[3]], f0[2 * ids[2] + 1] - f0[2 * ids[3] + 1])
                top1 = np.hypot(fr[2 * ids[2]] - fr[2 * ids[3]], fr[2 * ids[2] + 1] - fr[2 * ids[3] + 1])
                q = float(np.clip((1 - top1 / max(1e-6, top0)) * 4 + .5, 0, 1))
                col = _lerp(pal["muscle0"], pal["muscle1"], q)
            else:
                col = pal["gel"] if c["ty"] == 1 else pal["bone"]
            d.polygon(pts, fill=col + (255,))
            d.line(pts + [pts[0]], fill=_lerp(col, pal["ink"], .55) + (215,), width=max(1, int(1.1 * S)), joint="curve")
        lab = panel.labels[i]
        dist = np.mean(fr[0::2]) - r["x0"]
        is_lead = (i == lead and n > 1)
        d.text((24 * S, top + 18 * S), lab, font=font(int(19 * S), "serif"), fill=pal["ink"] + (255 if (is_lead or n == 1) else 200,))
        d.text((24 * S, top + 44 * S), f"{dist:5.1f} m", font=font(14 * S, "mono"), fill=(pal["flag"] if is_lead else pal["mute"]) + (255,))
    if panel.title:
        d.text((24 * S, 14 * S), panel.title, font=font(27 * S, "serif"), fill=pal["ink"] + (255,))
    if panel.subtitle:
        d.text((24 * S, 48 * S), panel.subtitle, font=font(15 * S, "italic"), fill=pal["mute"] + (255,))
    img.alpha_composite(layer, (x0, y0))


def _title_card(w, h, pal, S, lines, t):
    img = _bg(w, h, pal).convert("RGBA")
    d = ImageDraw.Draw(img, "RGBA")
    a = int(255 * min(1, t / 0.8) * min(1, max(0, (1.0 - t) / 0.6 if False else 1)))
    y = h * 0.40
    for kind, txt, px in lines:
        d.text((w / 2, y), txt, font=font(int(px * S), kind), fill=pal["ink" if kind != "italic" else "mute"] + (a,), anchor="mm")
        y += px * S * 1.5
    return img


def render_video(path: str, panels, *, size=(1280, 720), fps: int = 30, theme: str = "paper", intro=None, outro=None, hold: float = 0.8,
                 music: bool = True, supersample: int = 2, progress: bool = False, footer: str = ""):
    """Render panels (stacked top to bottom) to an mp4. ``intro``/``outro`` are lists of (kind, text, px) for a title card."""
    pal = PAPER if theme in ("paper", "light") else INK
    W, H = size
    S = supersample
    n_roll = max(len(r["frames"]) for p in panels for r in p.rollouts)
    src_fps = panels[0].rollouts[0]["fps"]
    stride = src_fps / fps
    nrf = int(n_roll / stride) + int(hold * fps)
    nin = int(2.6 * fps) if intro else 0
    nout = int(2.8 * fps) if outro else 0
    total = nin + nrf + nout
    try:
        import imageio_ffmpeg
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        ffmpeg_exe = "ffmpeg"
    cmd = [ffmpeg_exe, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-"]
    wav = None
    if music:
        wav = tempfile.NamedTemporaryFile(suffix=".wav", delete=False).name
        _audio.score(total / fps + 0.5, path=wav)
        cmd += ["-i", wav, "-c:a", "aac", "-b:a", "160k", "-shortest"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", path]
    pr = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    ph = H / len(panels)
    for p in panels:
        p.cam = None
        p.cams_y = None
    try:
        for f in range(total):
            if f < nin:
                t = f / fps
                img = _title_card(W * S, H * S, pal, S, intro, min(t, 2.6 - t + 0.0) if False else min(t, 1.0))
                fade = min(1.0, (2.6 - t) / 0.5)
            elif f >= nin + nrf:
                t = (f - nin - nrf) / fps
                img = _title_card(W * S, H * S, pal, S, outro, min(t, 1.0))
                fade = 1.0
            else:
                k = int((f - nin) * stride)
                img = _bg(W * S, H * S, pal).convert("RGBA")
                for i, p in enumerate(panels):
                    _draw_panel(img, (0, i * ph, W, (i + 1) * ph), p, k, pal, S, src_fps)
                    if i:
                        ImageDraw.Draw(img).line([(0, i * ph * S), (W * S, i * ph * S)], fill=pal["faint"], width=S)
                d = ImageDraw.Draw(img, "RGBA")
                if footer:
                    d.text((W * S - 24 * S, 42 * S), footer, font=font(12 * S, "mono"), fill=pal["faint"] + (255,), anchor="rt")
                tt = k / src_fps
                d.text((W * S - 24 * S, 20 * S), f"t = {tt:4.1f} s", font=font(14 * S, "mono"), fill=pal["mute"] + (255,), anchor="rt")
                fade = min(1.0, (f - nin) / (0.4 * fps) + 0.001)
            out = img.convert("RGB").resize((W, H), Image.LANCZOS)
            if fade < 1:
                bg = _bg(W, H, pal)
                out = Image.blend(bg, out, max(0.0, min(1.0, fade)))
            pr.stdin.write(out.tobytes())
            if progress and f % 60 == 0:
                print(f"  frame {f}/{total}", flush=True)
    finally:
        pr.stdin.close()
        pr.wait()
        if wav:
            os.unlink(wav)
    return path
