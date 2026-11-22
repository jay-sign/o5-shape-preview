"""Film a recorded MuJoCo trajectory in Blender from a workflow (parent process side).

``film_trajectory`` saves the trajectory, renders it with :func:`shape_tools.replay.render_replay` in a fresh Blender
process, and returns the render summary. Workflows call it so every kit shares one presentation path.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from kernel.lab.trajectory import save_trajectory

from .runner import run_bpy


def film_trajectory(session, traj: dict, quality: str = "fast", width: int = 0, height: int = 0, max_frames: int = 0,
                    make_glb: bool = False, video_name: str = "cinematic.mp4", label: str = "", data_dir: str = "replay_data",
                    orbit_deg: float = 35.0, cam_distance: float = 3.6, draft: bool = True) -> dict[str, Any]:
    """Render ``traj`` into the session's artifacts folder. Returns ``{"ok", "video", "frames", "engine", "resolution", "error"}``.

    A cinematic render takes long, so with ``draft=True`` a fast draft of the same motion is rendered first and shown at once
    (``session.draft_ready``); the cinematic film then replaces it as the final."""
    exp = session.exp
    if quality == "cinematic" and draft:
        stem = video_name.rsplit(".", 1)[0]
        quick = film_trajectory(session, traj, quality="fast", width=0, height=0, max_frames=48, video_name=f"{stem}_draft.mp4", label=label,
                                data_dir=f"{data_dir}_draft", orbit_deg=orbit_deg, cam_distance=cam_distance, draft=False)
        if quick["ok"]:
            session.draft_ready(quick["video"], "Draft: the final film is still rendering")

    manifest = save_trajectory(traj, Path(exp.dir) / data_dir)
    if quality == "cinematic" and not max_frames:
        max_frames = 150
    args = {"manifest_path": str(manifest), "out_dir": str(exp.artifacts_dir), "quality": quality, "width": width, "height": height,
            "max_frames": max_frames, "video_name": video_name, "stills": True, "make_glb": make_glb, "make_blend": False,
            "label": label, "orbit_deg": orbit_deg, "cam_distance": cam_distance}
    out = run_bpy(f"from shape_tools.replay import render_replay\nemit(render_replay(**{args!r}))\n", cwd=exp.dir,
                  timeout=900 if quality == "fast" else 3600)
    if not out["ok"] or not out.get("data"):
        return {"ok": False, "error": (out.get("error") or out.get("stderr") or "")[-500:]}
    d = out["data"]
    for name in d.get("artifacts", []):
        session._note(name)
    look = _look(session, d.get("artifacts", []), exp.artifacts_dir)
    return {"look": look, "ok": True, "video": d.get("video"), "frames": d.get("frames"), "engine": d.get("engine"),
            "resolution": d.get("resolution"), "artifacts": d.get("artifacts", [])}


def _look(session, names: list[str], folder) -> dict[str, Any]:
    """The cheap look at the result: judge the rendered stills (too dark, blown out, empty) before anyone watches the film."""
    from .stage import check_stills
    stills = [Path(folder) / n for n in names if str(n).lower().endswith((".png", ".jpg", ".jpeg"))]
    if not stills:
        return {"checked": 0, "passed": True, "problems": []}
    res = check_stills(stills)
    session.quality_problems.extend(p for p in res["problems"] if p not in session.quality_problems)
    return {"checked": res["checked"], "passed": res["passed"], "problems": res["problems"]}
