"""Shared MuJoCo camera work for lab videos: smooth follow camera, slow orbit, labelled HUD."""
from __future__ import annotations

import numpy as np
import mujoco


class Recorder:
    def __init__(self, model, width: int = 640, height: int = 360, label: str = "", orbit_deg: float = 25.0):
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
