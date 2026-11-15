"""Record MuJoCo rollouts as renderer-neutral trajectories (poses + scene description).

A trajectory is a manifest (JSON: bodies, geoms, terrain, fps) plus an array of per-frame body poses (NPZ).
`shape_tools.replay` turns it into a Blender scene; any other renderer could do the same.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import mujoco

_KIND = {int(mujoco.mjtGeom.mjGEOM_BOX): "box", int(mujoco.mjtGeom.mjGEOM_SPHERE): "sphere",
         int(mujoco.mjtGeom.mjGEOM_CAPSULE): "capsule", int(mujoco.mjtGeom.mjGEOM_CYLINDER): "cylinder",
         int(mujoco.mjtGeom.mjGEOM_ELLIPSOID): "ellipsoid"}


class TrajectoryRecorder:
    """Collects body poses. Call `capture(data)` each frame; `finish(fps)` returns the trajectory dict."""

    def __init__(self, model):
        self.model = model
        self.poses: list[np.ndarray] = []
        self.manifest = self._describe(model)

    @staticmethod
    def _describe(model) -> dict:
        bodies = []
        for b in range(1, model.nbody):
            geoms = []
            for g in range(model.ngeom):
                if model.geom_bodyid[g] != b:
                    continue
                kind = _KIND.get(int(model.geom_type[g]))
                if kind is None:
                    continue
                geoms.append({"kind": kind, "size": model.geom_size[g].tolist(), "pos": model.geom_pos[g].tolist(),
                              "quat": model.geom_quat[g].tolist(), "rgba": model.geom_rgba[g].tolist()})
            if geoms:
                bodies.append({"name": mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_BODY, b) or f"body{b}",
                               "body_id": b, "geoms": geoms})
        terrain = None
        if model.nhfield:
            gid = int(np.where(model.geom_type == mujoco.mjtGeom.mjGEOM_HFIELD)[0][0])
            terrain = {"nrow": int(model.hfield_nrow[0]), "ncol": int(model.hfield_ncol[0]),
                       "size": model.hfield_size[0].tolist(), "pos": model.geom_pos[gid].tolist(),
                       "rgba": model.geom_rgba[gid].tolist()}
        return {"bodies": bodies, "terrain": terrain, "up_axis": "Z"}

    def capture(self, data) -> None:
        ids = [b["body_id"] for b in self.manifest["bodies"]]
        pose = np.concatenate([data.xpos[ids], data.xquat[ids]], axis=1)       # (B, 7): xyz + wxyz
        self.poses.append(pose.astype(np.float32))

    def finish(self, fps: float, camera: str = "follow") -> dict:
        """camera: 'follow' tracks the first body (a walker); 'frame_all' keeps the whole scene in view (dominoes, towers)."""
        return {"manifest": {**self.manifest, "fps": float(fps), "frames": len(self.poses), "camera": camera},
                "poses": np.stack(self.poses) if self.poses else np.zeros((0, len(self.manifest["bodies"]), 7), np.float32),
                "hfield": np.array(self.model.hfield_data, np.float32).reshape(
                    int(self.model.hfield_nrow[0]), int(self.model.hfield_ncol[0])) if self.model.nhfield else None}


def save_trajectory(traj: dict, directory: str | Path, name: str = "trajectory") -> Path:
    """Write `<name>.json` (manifest) and `<name>.npz` (poses, hfield). Returns the manifest path."""
    d = Path(directory); d.mkdir(parents=True, exist_ok=True)
    arrays = {"poses": traj["poses"]}
    if traj.get("hfield") is not None:
        arrays["hfield"] = traj["hfield"]
    np.savez_compressed(d / f"{name}.npz", **arrays)
    (d / f"{name}.json").write_text(json.dumps({**traj["manifest"], "poses_file": f"{name}.npz"}, indent=1), encoding="utf-8")
    return d / f"{name}.json"
