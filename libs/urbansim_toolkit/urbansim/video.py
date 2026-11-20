"""Simulation videos: smooth, interpolated, with a clock and live statistics.

    city.save_video("traffic.mp4")                                  # one scenario
    us.render_comparison_video(base, alt, "before_after.mp4")       # side by side, same camera and clock
    city.save_video("zoom.mp4", camera=[(0, (0, 0, 1500)), (20, (400, 200, 350))])   # moving camera

The microsimulation records vehicle positions once per ``record_dt`` simulated seconds. The video engine
interpolates between those recordings, so the output is smooth at any frame rate and playback speed.
MP4 and WebM need ffmpeg (on PATH, or ``pip install imageio-ffmpeg``); GIF needs nothing extra.
"""
from __future__ import annotations

import math
import shutil
import subprocess
from pathlib import Path

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle

from .config import THEME
from .model import City, UrbanSimError
from .render import CMAP, CityRenderer

SIZES = {"360p": (640, 360), "480p": (854, 480), "720p": (1280, 720), "1080p": (1920, 1080), "square": (1080, 1080)}
CRF = {"draft": 30, "good": 24, "high": 19, "max": 15}


def find_ffmpeg() -> str | None:
    p = shutil.which("ffmpeg")
    if p:
        return p
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


class _Writer:
    def __init__(self, path, w, h, fps, quality, total):
        self.path, self.w, self.h = Path(path), w, h
        self.path.parent.mkdir(parents=True, exist_ok=True)
        ext = self.path.suffix.lower()
        self.proc, self.frames = None, []
        self.stride = max(1, math.ceil(total / 260)) if ext == ".gif" else 1
        self.gif_fps, self.n = fps / self.stride, 0
        if ext == ".gif":
            return
        ff = find_ffmpeg()
        if ff is None:
            raise UrbanSimError("ffmpeg was not found, so .mp4/.webm cannot be written. Install it "
                                "(https://ffmpeg.org), or run `pip install imageio-ffmpeg`, or save as .gif.")
        crf = CRF.get(quality, 19)
        codec = (["-c:v", "libvpx-vp9", "-b:v", "0", "-crf", str(crf + 12), "-row-mt", "1", "-pix_fmt", "yuv420p"]
                 if ext == ".webm" else
                 ["-c:v", "libx264", "-preset", "medium", "-crf", str(crf), "-pix_fmt", "yuv420p",
                  "-movflags", "+faststart"])
        self.proc = subprocess.Popen([ff, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba",
                                      "-s", f"{w}x{h}", "-r", str(fps), "-i", "-", "-an", *codec, str(self.path)],
                                     stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    def write(self, rgba: np.ndarray):
        if self.proc is not None:
            try:
                self.proc.stdin.write(rgba.tobytes())
            except BrokenPipeError:
                raise UrbanSimError("ffmpeg stopped unexpectedly: " + self.proc.stderr.read().decode()[-400:])
        else:
            if self.n % self.stride == 0:
                from PIL import Image
                im = Image.fromarray(rgba[..., :3])
                if im.width > 900:
                    im = im.resize((900, int(im.height * 900 / im.width)), Image.LANCZOS)
                self.frames.append(im.convert("P", palette=Image.ADAPTIVE, colors=128))
            self.n += 1

    def close(self):
        if self.proc is not None:
            self.proc.stdin.close()
            err = self.proc.stderr.read().decode()
            if self.proc.wait() != 0:
                raise UrbanSimError("ffmpeg failed: " + err[-500:])
        else:
            self.frames[0].save(self.path, save_all=True, append_images=self.frames[1:],
                                duration=int(1000 / max(self.gif_fps, 1)), loop=0)


class _Sampler:
    """Position of every vehicle at an arbitrary simulated time (linear interpolation between frames)."""

    def __init__(self, micro):
        f = micro.frames
        if not f or len(f.get("t", [])) == 0:
            raise UrbanSimError("This simulation has no recorded frames. Run it with record=True.")
        self.t, self.off, self.xy, self.sp = f["t"], f["offsets"], f["xy"], f["speed"]
        self.id, self.kind = f.get("id"), f.get("kind")
        self._key, self._pair = None, None

    def at(self, T: float):
        t, n = self.t, len(self.t)
        T = float(np.clip(T, t[0], t[-1]))
        a = min(max(int(np.searchsorted(t, T, side="right")) - 1, 0), n - 1)
        b = min(a + 1, n - 1)
        sa = slice(self.off[a], self.off[a + 1])
        xa, va = self.xy[sa], self.sp[sa]
        ka = self.kind[sa] if self.kind is not None else None
        if b == a or self.id is None:
            return xa, va, ka
        sb = slice(self.off[b], self.off[b + 1])
        al = (T - t[a]) / max(t[b] - t[a], 1e-9)
        if self._key != a:
            _, ia, ib = np.intersect1d(self.id[sa], self.id[sb], assume_unique=True, return_indices=True)
            self._key, self._pair = a, (ia, ib)
        ia, ib = self._pair
        xb = self.xy[sb]
        pos = [xa[ia] * (1 - al) + xb[ib] * al]
        spd = [va[ia] * (1 - al) + self.sp[sb][ib] * al]
        kd = [ka[ia]] if ka is not None else None
        only_a = np.setdiff1d(np.arange(len(xa)), ia, assume_unique=True)
        only_b = np.setdiff1d(np.arange(len(xb)), ib, assume_unique=True)
        if al < 0.5 and len(only_a):       # still visible: about to leave
            pos.append(xa[only_a]); spd.append(va[only_a])
            kd and kd.append(ka[only_a])
        if al >= 0.5 and len(only_b):      # just appeared
            pos.append(xb[only_b]); spd.append(self.sp[sb][only_b])
            kd and kd.append(self.kind[sb][only_b])
        return np.vstack(pos), np.concatenate(spd), (np.concatenate(kd) if kd else None)


def _fit(extent, aspect):
    x0, y0, x1, y1 = extent
    cx, cy, w, h = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
    if w / h < aspect:
        w = h * aspect
    else:
        h = w / aspect
    return cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2


def _camera_extent(keys, t, aspect):
    """Smoothly interpolate ``[(video_seconds, (cx, cy, half_width)), ...]``."""
    keys = sorted(keys, key=lambda k: k[0])
    if t <= keys[0][0]:
        c = keys[0][1]
    elif t >= keys[-1][0]:
        c = keys[-1][1]
    else:
        for (t0, c0), (t1, c1) in zip(keys, keys[1:]):
            if t0 <= t <= t1:
                u = (t - t0) / max(t1 - t0, 1e-9)
                u = u * u * (3 - 2 * u)  # ease in-out
                c = tuple(a + (b - a) * u for a, b in zip(c0, c1))
                break
    cx, cy, hw = c
    return cx - hw, cy - hw / aspect, cx + hw, cy + hw / aspect


def _clock(start: str, sec: float) -> str:
    h, m = (int(x) for x in start.split(":")[:2])
    s = int(h * 3600 + m * 60 + sec)
    return f"{s // 3600 % 24:02d}:{s // 60 % 60:02d}:{s % 60:02d}"


def _render(specs, path, size="720p", fps=30, speed=10.0, mode="style", extent=None, camera=None,
            clock_start="08:00", hud=True, intro=1.2, outro=0.8, quality="high", halo=True, details=True,
            progress=None, footer=None):
    """specs: list of (city, micro, label). One or two panels."""
    W, H = SIZES.get(size, size) if isinstance(size, str) else size
    W, H = W - W % 2, H - H % 2
    th = THEME
    n = len(specs)
    dpi, k = 100, H / 720.0
    fig = Figure(figsize=(W / dpi, H / dpi), dpi=dpi, facecolor=th["bg"])
    canvas = FigureCanvasAgg(fig)
    samplers = [_Sampler(m) for _, m, _ in specs]
    span = min(float(s.t[-1]) for s in samplers)
    t0 = float(samplers[0].t[0])
    n_main = int(math.ceil((span - t0) / speed * fps)) + 1
    n_intro, n_outro = int(intro * fps), int(outro * fps)
    total = n_intro + n_main + n_outro
    writer = _Writer(path, W, H, fps, quality, total)

    pw = W / n
    base_ext = extent or specs[0][0].bounds
    if n == 2:
        a, b = specs[0][0].bounds, specs[1][0].bounds
        base_ext = extent or (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))
    aspect = pw / H
    panels = []
    for i, (city, micro, label) in enumerate(specs):
        ax = fig.add_axes([i / n, 0, 1 / n, 1])
        r = CityRenderer(city, th)
        res = city.results.get("assignment") if mode != "style" else None
        ext = _fit(base_ext, aspect)
        r.draw(ax, mode, res, None, True, ext, None, 0, legend=False, details=details)
        ax.set_aspect("equal", adjustable="datalim")
        ax.apply_aspect(); r.rescale(ax)
        ax.text(0.02, 0.97, label, transform=ax.transAxes, va="top", color=th["text"], fontsize=15 * k,
                fontweight="semibold")
        panels.append((ax, r))
    if n == 2:
        fig.add_artist(Rectangle((0.4985, 0), 0.003, 1, transform=fig.transFigure, fc=th["bg"], ec="none", zorder=50))
    cax = panels[0][0].inset_axes([0.02, 0.04, 0.15, 0.014])
    cax.imshow(np.linspace(1, 0, 128)[None, :], aspect="auto", cmap=CMAP)
    cax.set_xticks([]); cax.set_yticks([])
    for sp in cax.spines.values():
        sp.set_visible(False)
    panels[0][0].text(0.02, 0.07, "vehicle speed", transform=panels[0][0].transAxes, color=th["muted"], fontsize=8 * k)
    panels[0][0].text(0.17, 0.065, "free flow  →  stopped", transform=panels[0][0].transAxes, color=th["muted"],
                      fontsize=8 * k, ha="right", va="top")
    if footer:
        fig.text(0.5, 0.035, footer, color=th["accent"], fontsize=11 * k, ha="center")
    canvas.draw()
    bg = canvas.copy_from_bbox(fig.bbox)
    moving = bool(camera)

    dyn = []  # per-frame artists, created after the background snapshot
    for ax, r in panels:
        hl = ax.scatter([0], [0], c=[0.0], s=10, cmap=CMAP, vmin=0, vmax=1, alpha=0.22, linewidths=0, zorder=10.9) if halo else None
        if hl is not None:
            hl.set_offsets(np.zeros((0, 2)))
        stat = ax.text(0.98, 0.03, "", transform=ax.transAxes, ha="right", va="bottom", color=th["muted"],
                       fontsize=10 * k) if hud else None
        dyn.append((hl, stat))
    clock = fig.text(0.5 if n == 2 else 0.985, 0.965, "", color=th["text"], fontsize=22 * k, ha="center" if n == 2 else "right",
                     va="top", fontweight="semibold", family="monospace") if hud else None
    veil = Rectangle((0, 0), 1, 1, transform=fig.transFigure, fc=th["bg"], ec="none", zorder=100, alpha=0)
    fig.add_artist(veil)
    title = fig.text(0.5, 0.55, specs[0][0].name if n == 1 else "Scenario comparison", color=th["text"], fontsize=34 * k,
                     ha="center", va="center", fontweight="semibold", alpha=0, zorder=101)
    sub = fig.text(0.5, 0.46, specs[0][2] if n == 1 else f"{specs[0][2]}  vs  {specs[1][2]}", color=th["muted"],
                   fontsize=16 * k, ha="center", va="center", alpha=0, zorder=101)
    free = 50.0

    def draw(T, cam_t, veil_a):
        for (ax, r), (hl, stat), sm in zip(panels, dyn, samplers):
            xy, sp, kd = sm.at(T)
            r.set_vehicles(xy[:, 0], xy[:, 1], sp, free, kd)
            if hl is not None:
                hl.set_offsets(xy if len(xy) else np.zeros((0, 2)))
                hl.set_array(1 - np.clip(sp / free, 0, 1))
                hl.set_sizes(r.veh.get_sizes() * 3.4)
            if stat is not None:
                stat.set_text(f"{len(xy)} vehicles · {sp.mean() if len(sp) else 0:.0f} km/h")
            if moving:
                ax.set_xlim(*_camera_extent(camera, cam_t, aspect)[0::2])
                ax.set_ylim(*_camera_extent(camera, cam_t, aspect)[1::2])
                r.rescale(ax)
        if clock is not None:
            clock.set_text(_clock(clock_start, T - t0))
        veil.set_alpha(veil_a * 0.8)
        title.set_alpha(veil_a); sub.set_alpha(veil_a)
        if moving:
            canvas.draw()
        else:
            canvas.restore_region(bg)
            for (ax, r), (hl, stat) in zip(panels, dyn):
                if hl is not None:
                    ax.draw_artist(hl)
                ax.draw_artist(r.veh)
                if stat is not None:
                    ax.draw_artist(stat)
            for art in (clock, veil, title, sub):
                if art is not None:
                    fig.draw_artist(art)
        writer.write(np.asarray(canvas.buffer_rgba()))

    try:
        for j in range(n_intro):  # title card fading out
            draw(t0, 0.0, 1.0 - j / max(n_intro - 1, 1) if j > n_intro * 0.4 else 1.0)
        for j in range(n_main):
            draw(t0 + j * speed / fps, j / fps, 0.0)
            if progress and j % 8 == 0:
                progress((n_intro + j) / total)
        for j in range(n_outro):
            draw(span, n_main / fps, 0.0)
        writer.close()
    except Exception:
        try:
            if writer.proc:
                writer.proc.kill()
        finally:
            raise
    if progress:
        progress(1.0)
    return Path(path)


def render_video(city: City, path="simulation.mp4", micro=None, size="720p", fps: int = 30, speed: float = 10.0,
                 mode: str = "style", extent=None, camera=None, clock_start: str = "08:00", hud: bool = True,
                 intro: float = 1.2, outro: float = 0.8, quality: str = "high", halo: bool = True,
                 details: bool = True, progress=None, label: str | None = None) -> Path:
    """Render a recorded microsimulation to a video.

    ``speed``: simulated seconds per video second (10 = ten times faster than real time).
    ``extent``: ``(x0, y0, x1, y1)`` metres to show (default whole map).
    ``camera``: moving camera ``[(video_seconds, (centre_x, centre_y, half_width_m)), ...]`` (slower to render).
    ``mode``: background colouring (``"style"`` or ``"vc"``, ``"speed"``, ... after ``city.assign()``).
    ``size``: ``"360p" | "480p" | "720p" | "1080p" | "square"`` or ``(width, height)``.
    ``path`` ends in ``.mp4``, ``.webm`` or ``.gif``.
    """
    micro = micro or city.results.get("micro")
    if micro is None:
        if "assignment" not in city.results:
            city.assign()
        micro = city.simulate(record=True)
    return _render([(city, micro, label or city.scenario)], path, size, fps, speed, mode, extent, camera,
                   clock_start, hud, intro, outro, quality, halo, details, progress)


def render_comparison_video(a: City, b: City, path="comparison.mp4", size="1080p", fps: int = 30,
                            speed: float = 10.0, mode: str = "style", extent=None, camera=None,
                            clock_start: str = "08:00", hud: bool = True, intro: float = 1.2, outro: float = 0.8,
                            quality: str = "high", halo: bool = True, details: bool = True, progress=None) -> Path:
    """Two scenarios side by side with a shared clock and camera. Scenarios without a recorded run are
    simulated with the same random seed, so differences come from the edits, not from luck."""
    specs = []
    for c in (a, b):
        m = c.results.get("micro")
        if m is None:
            if "assignment" not in c.results:
                c.assign()
            m = c.simulate(record=True, seed=1)
        specs.append((c, m, c.scenario))
    d = specs[1][1].metrics["avg_speed_kmh"] - specs[0][1].metrics["avg_speed_kmh"]
    t = specs[1][1].metrics["mean_travel_time_min"] - specs[0][1].metrics["mean_travel_time_min"]
    footer = f"{b.scenario} vs {a.scenario}: average speed {d:+.1f} km/h · mean trip time {t:+.1f} min"
    return _render(specs, path, size, fps, speed, mode, extent, camera, clock_start, hud, intro, outro, quality,
                   halo, details, progress, footer)
