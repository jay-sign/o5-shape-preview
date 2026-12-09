"""Turn rendered crush frames into the finished film: colour grade, live data HUD, result card, H.264 video.

    python crush_film.py <sim.npz> <frames_dir> <out.mp4>

Every number on screen is read from the simulation record (nothing is typed in by hand).
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[2]
G = 9.81
FPS = 24
INK = (244, 246, 250)
DIM = (170, 178, 190)
ACCENT = (255, 176, 46)
HOT = (255, 94, 70)


def font(name, weight, px):
    try:
        import libs_path  # noqa: F401
        from o5_studio import fonts as o5_fonts
        return o5_fonts.pil(name, weight, px)
    except Exception:
        font_dir = ROOT / "libs" / "o5_studio" / "o5_studio" / "assets" / "fonts"
        p = font_dir / name / f"{name}-{weight}.ttf"
        return ImageFont.truetype(str(p), px) if p.is_file() else ImageFont.load_default()


def speed_at(tr):
    if __package__:
        from . import crush_render as R
    else:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import crush_render as R
    return float(R.speed_curve(np.array([tr]))[0])


def grade(im: Image.Image, strength=1.0) -> Image.Image:
    a = np.asarray(im).astype(np.float32) / 255.0
    # gentle S curve, warm highlights, cool shadows
    a = a + strength * 0.25 * (a - 0.5) * (1 - np.abs(2 * a - 1)) * 2
    lum = a.mean(axis=2, keepdims=True)
    a = a * (1 + strength * np.array([0.05, 0.015, -0.05])[None, None, :] * lum) + strength * np.array([-0.012, 0.0, 0.02]) * (1 - lum)
    h, w = a.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2)
    a = a * (1 - 0.12 * strength * np.clip(r - 0.55, 0, 1) ** 1.6)[..., None]
    return Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))


def panel(base: Image.Image, box, radius=14, alpha=150):
    ov = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    d.rounded_rectangle(box, radius=radius, fill=(10, 14, 20, alpha), outline=(255, 255, 255, 34), width=1)
    return Image.alpha_composite(base.convert("RGBA"), ov)


def sparkline(d, box, xs, ys, cursor_x, color, ymax):
    x0, y0, x1, y1 = box
    d.line([(x0, y1), (x1, y1)], fill=(255, 255, 255, 50), width=1)
    pts = [(x0 + (x - xs[0]) / (xs[-1] - xs[0]) * (x1 - x0), y1 - min(y / ymax, 1) * (y1 - y0)) for x, y in zip(xs, ys)]
    d.line(pts, fill=color, width=2)
    cx = x0 + (cursor_x - xs[0]) / (xs[-1] - xs[0]) * (x1 - x0)
    d.line([(cx, y0), (cx, y1)], fill=(255, 255, 255, 120), width=1)


def compose_film(sim_path: str | Path, frames_dir: str | Path, out_mp4: str | Path) -> dict:
    sim_path, frames_dir, out_mp4 = str(sim_path), str(frames_dir), str(out_mp4)
    z = np.load(sim_path, allow_pickle=True)
    meta = json.loads(str(z["meta"]))
    t, force, en = z["t"], z["contact_force"] / 1e3, z["energy"]
    bz = z["block_c"][:, 2]
    pen_all = float(meta["c0"][2]) - bz                                        # how far the block has sunk since first touching the car
    k = 4
    fsm = np.convolve(force, np.ones(k) / k, mode="same")                   # 4 ms mean: what a structure feels
    tl = json.load(open(Path(frames_dir) / "timeline.json"))
    taus, t_fall = np.array(tl["taus"]), tl["t_fall"]
    nfr = len(taus)
    ke0 = meta["ke_impact_kj"]
    W, H = Image.open(Path(frames_dir) / "f_0000.png").size
    s = W / 960.0
    F = dict(title=font("Outfit", 600, int(21 * s)), sub=font("Outfit", 400, int(13 * s)), lab=font("Outfit", 400, int(11 * s)),
             big=font("Outfit", 600, int(24 * s)), badge=font("Outfit", 600, int(13 * s)), card_t=font("Outfit", 600, int(34 * s)),
             card_v=font("Outfit", 600, int(40 * s)), card_l=font("Outfit", 400, int(14 * s)))
    out_dir = Path(frames_dir).parent / "final_frames"
    out_dir.mkdir(exist_ok=True)
    hold = int(3.2 * FPS)
    peak_f = float(fsm.max())
    plastic_end = en[-1, 4] / 1e3
    stats = dict(peak_force_kn=peak_f, plastic_kj=plastic_end, crush_m=float(pen_all.max()), glass_pct=100 * float(meta['glass_broken_fraction']), ratio=float(meta.get('roof_strength_to_weight', 0)))
    for f in range(nfr + hold):
        fi = min(f, nfr - 1)
        src = Path(frames_dir) / f"f_{fi:04d}.png"
        if not src.exists():
            break
        im = grade(Image.open(src).convert("RGB")).convert("RGBA")
        tau = taus[fi]
        tr = tau - t_fall
        d0 = ImageDraw.Draw(im)
        # ---------------- title (fades in, then out)
        ft = f / FPS
        ta = min(1, ft / 0.6) * min(1, max(0, (3.0 - ft) / 0.8))
        # ---------------- HUD
        if f < nfr:
            x0, y0 = int(26 * s), int(112 * s)
            im = panel(im, (x0, y0, x0 + int(326 * s), y0 + int(176 * s)), alpha=120)
            d = ImageDraw.Draw(im)
            if tr <= 0:
                v = G * tau
                height = max(0.0, meta["drop_height"] - 0.5 * G * tau ** 2)
                rows = [("FALLING", "", None), ("Speed", f"{v:4.1f} m/s  ({v * 3.6:3.0f} km/h)", None), ("Height above roof", f"{height:4.1f} m", None),
                        ("Kinetic energy", f"{0.5 * meta['block_mass'] * v * v / 1e3:5.0f} kJ", None)]
                cur_t, cf, ef, cb = 0, 0.0, 0.0, 0.0
            else:
                i = min(int(tr / 1e-3), len(t) - 1)
                bv = float(np.linalg.norm(np.gradient(z["block_c"][:, :], t, axis=0)[i]))
                cf, ef, cb = float(fsm[i]), float(en[i, 4] / 1e3), float(max(pen_all[: i + 1].max(), 0))
                rows = [("IMPACT", f"t = +{tr * 1000:4.0f} ms", None), ("Contact force", f"{cf:6.0f} kN", HOT if cf > 0.6 * peak_f else None),
                        ("Block sank", f"{cb:4.2f} m into the car", None), ("Absorbed", f"{ef:4.0f} kJ of {ke0:.0f} kJ", ACCENT)]
            d.text((x0 + 18 * s, y0 + 12 * s), rows[0][0], font=F["badge"], fill=ACCENT)
            d.text((x0 + 100 * s, y0 + 12 * s), rows[0][1], font=F["badge"], fill=DIM)
            for n, (lab, val, col) in enumerate(rows[1:]):
                yy = y0 + (38 + n * 25) * s
                d.text((x0 + 18 * s, yy + 3 * s), lab, font=F["lab"], fill=DIM)
                d.text((x0 + 140 * s, yy), val, font=F["sub"], fill=col or INK)
            if tr > 0:
                m = min(int(0.55 / 1e-3), len(t) - 1)
                sparkline(d, (x0 + 18 * s, y0 + 128 * s, x0 + 300 * s, y0 + 160 * s), t[:m], fsm[:m], tr, HOT, peak_f * 1.05)
                d.text((x0 + 18 * s, y0 + 112 * s), "contact force over time", font=F["lab"], fill=DIM)
            # slow motion badge
            sp = speed_at(tr)
            if sp < 0.95:
                txt = f"SLOW MOTION  x{sp:.2f}" if sp >= 0.1 else f"SLOW MOTION  x{sp:.3f}"
                bw = int(176 * s)
                im = panel(im, (W - bw - int(26 * s), int(22 * s), W - int(26 * s), int(52 * s)), radius=10, alpha=140)
                d = ImageDraw.Draw(im)
                d.ellipse((W - bw - int(14 * s), int(31 * s), W - bw - int(6 * s), int(39 * s)), fill=HOT)
                d.text((W - bw + int(2 * s), int(28 * s)), txt, font=F["badge"], fill=INK)
        d = ImageDraw.Draw(im)
        if ta > 0.02:
            lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
            dl = ImageDraw.Draw(lay)
            a = int(255 * ta)
            dl.text((int(34 * s), int(26 * s)), "o5 SHAPE", font=F["lab"], fill=(*ACCENT, a))
            dl.text((int(34 * s), int(42 * s)), "Impact & Damage", font=F["title"], fill=(*INK, a))
            dl.text((int(34 * s), int(72 * s)), f"{meta['block_mass']:,.0f} kg steel block dropped {meta['drop_height']:.0f} m onto a {meta['car_mass']:,.0f} kg sports car",
                    font=F["sub"], fill=(*DIM, a))
            im = Image.alpha_composite(im, lay)
        # ---------------- result card
        if f >= nfr - 1:
            u = min(1, (f - (nfr - 1)) / 14.0)
            lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
            dl = ImageDraw.Draw(lay)
            cw, chh = int(640 * s), int(190 * s)
            cx0, cy0 = (W - cw) // 2, int(H * 0.04)
            dl.rounded_rectangle((cx0, cy0, cx0 + cw, cy0 + chh), radius=int(18 * s), fill=(8, 12, 18, int(205 * u)), outline=(255, 255, 255, int(40 * u)), width=1)
            dl.text((cx0 + 28 * s, cy0 + 20 * s), "RESULT", font=F["lab"], fill=(*ACCENT, int(255 * u)))
            dl.text((cx0 + 28 * s, cy0 + 36 * s), f"Block sank {stats['crush_m']:.2f} m into the car", font=F["card_t"], fill=(*INK, int(255 * u)))
            cols = [(f"{ke0:.0f} kJ", "impact energy"), (f"{stats['plastic_kj']:.0f} kJ", "absorbed by crushing metal"),
                    (f"{stats['peak_force_kn'] / 1e3:.1f} MN", "peak contact force"), (f"{100 * stats['plastic_kj'] / ke0:.0f} %", "of energy dissipated")]
            for n, (v, lab) in enumerate(cols):
                x = cx0 + (28 + n * 150) * s
                dl.text((x, cy0 + 98 * s), v, font=font("Outfit", 600, int(26 * s)), fill=(*INK, int(255 * u)))
                dl.text((x, cy0 + 132 * s), lab, font=F["lab"], fill=(*DIM, int(255 * u)))
            dl.text((cx0 + 28 * s, cy0 + chh - 26 * s), f"Reduced-order crush model, roof strength calibrated to {stats['ratio']:.1f}x vehicle weight. Not certified crash FEA.", font=font("Outfit", 400, int(10 * s)), fill=(*DIM, int(200 * u)))
            im = Image.alpha_composite(im, lay)
        im.convert("RGB").save(out_dir / f"o_{f:04d}.png")
    try:
        import imageio_ffmpeg
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        ffmpeg_exe = "ffmpeg"
    subprocess.run([ffmpeg_exe, "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", str(out_dir / "o_%04d.png"),
                    "-vf", "scale=1280:720:flags=lanczos,format=yuv420p", "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-movflags", "+faststart", out_mp4], check=True)
    with open(Path(out_mp4).with_suffix(".stats.json"), "w", encoding="utf-8") as fh:
        json.dump(stats, fh)
    print("wrote", out_mp4, stats)
    return stats


def main():
    compose_film(*sys.argv[1:4])


if __name__ == "__main__":
    main()
