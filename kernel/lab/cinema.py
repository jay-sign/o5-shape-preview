"""Shared MuJoCo camera work for lab videos: smooth follow camera, slow orbit, labelled HUD."""
from __future__ import annotations

import numpy as np
import mujoco


class Recorder:
    def __init__(self, model, width: int = 800, height: int = 450, label: str = "", orbit_deg: float = 25.0):
        self.model, self.w, self.h, self.label = model, width, height, label
        self.renderer = mujoco.Renderer(model, height, width)
        self.cam = mujoco.MjvCamera()
        self.cam.type = mujoco.mjtCamera.mjCAMERA_FREE
        self.cam.distance, self.cam.elevation = 3.4, -20.0
        self._look = None
        self._az0, self._orbit = 150.0, orbit_deg
        self.n = 0

    def frame(self, data, x0: float = 0.0, total_frames: int = 200):
        pos = np.array([data.qpos[0], data.qpos[1], 0.35])
        self._look = pos if self._look is None else 0.9 * self._look + 0.1 * pos     # smooth follow
        self.cam.lookat[:] = self._look
        self.cam.azimuth = self._az0 + self._orbit * min(self.n / max(total_frames, 1), 1.0)
        self.renderer.update_scene(data, self.cam)
        img = self.renderer.render().copy()
        self.n += 1
        return self._hud(img, f"{data.qpos[0] - x0:+.1f} m")

    def _hud(self, img, text: str):
        try:
            from PIL import Image, ImageDraw
            im = Image.fromarray(img); d = ImageDraw.Draw(im, "RGBA")
            d.rectangle([0, 0, self.w, 26], fill=(15, 20, 30, 150))
            d.text((10, 7), self.label, fill=(255, 255, 255, 255))
            d.text((self.w - 80, 7), text, fill=(255, 220, 120, 255))
            return np.asarray(im)
        except Exception:
            return img

    def close(self):
        self.renderer.close()


def outcome_banner(img, ok: bool, headline: str, detail: str = ""):
    """Stamp a result card over the lower-left of a frame (used for the final hold of every lab video)."""
    try:
        from PIL import Image, ImageDraw
    except Exception:
        return img
    im = Image.fromarray(img).convert("RGBA"); d = ImageDraw.Draw(im, "RGBA")
    h = im.size[1]
    col = (46, 190, 140, 235) if ok else (226, 84, 96, 235)
    w = max(210, int(d.textlength(detail)) + 36, int(d.textlength(headline)) + 36)
    d.rounded_rectangle([14, h - 66, 14 + w, h - 14], radius=10, fill=(10, 14, 22, 215), outline=col, width=2)
    d.text((28, h - 58), headline, fill=col)
    if detail:
        d.text((28, h - 38), detail, fill=(220, 228, 238, 255))
    return np.asarray(im.convert("RGB"))


def wrap_clip(frames: list, ok: bool, headline: str, detail: str = "", fps: int = 25, lead_s: float = 0.8, tail_s: float = 2.0) -> list:
    """Give a clip a short lead-in and an outcome hold, so it never starts or ends abruptly."""
    if not frames:
        return frames
    final = outcome_banner(frames[-1], ok, headline, detail)
    return [frames[0]] * int(lead_s * fps) + frames[:-1] + [final] * max(1, int(tail_s * fps))


def rollout_outcome(info: dict, dist: float, steps_s: float, goal_x: float = 11.0) -> tuple[bool, str, str]:
    """(ok, headline, detail) for a locomotion rollout that ended with `info` (from LocomotionEnv.step)."""
    if info.get("fallen"):
        return False, "FELL OVER", f"{dist:.1f} m in {steps_s:.1f} s"
    if info.get("x", 0.0) > goal_x:
        return True, "REACHED THE FAR END", f"{dist:.1f} m in {steps_s:.1f} s"
    return dist > 1.0, "TIME UP", f"{dist:.1f} m in {steps_s:.1f} s"
