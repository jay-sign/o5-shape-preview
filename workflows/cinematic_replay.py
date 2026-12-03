"""Cinematic replay workflow: record a MuJoCo rollout and re-render it in Blender (bpy, in a child process)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from kernel.lab.creature import Morphology, LocomotionEnv
from kernel.lab.trajectory import save_trajectory
from ._lab import Session
from .base import BaseWorkflow, WorkflowContext


class CinematicReplayWorkflow(BaseWorkflow):
    routing = 'Film a simulated walking creature, or a trajectory recorded earlier, as a Blender video (draft first, then the final; `cinematic` quality takes minutes)'

    @property
    def id(self) -> str:
        return "cinematic_replay"

    @property
    def tool_name(self) -> str:
        return "render_cinematic_replay"

    @property
    def title(self) -> str:
        return "Cinematic Blender Replay"

    @property
    def description(self) -> str:
        return (
            "Re-render a MuJoCo simulation as a Blender video with a follow camera, sky, shadows and terrain, plus review "
            "stills and an animated .glb. The physics stays MuJoCo's: Blender is only the renderer, so the motion is "
            "exactly what was simulated. Source: a walking creature (default body or a morphology from "
            "run_creature_morphology) on terrain of a chosen roughness and gravity, or a trajectory file recorded earlier. "
            "quality='fast' renders in about a minute; quality='cinematic' (path tracing) is much slower, minutes to tens "
            "of minutes depending on hardware."
        )

    @property
    def kind(self) -> str:
        return "visual_sim"

    def run(self, ctx: WorkflowContext, source: str = "creature_gait", morphology_json: str = "", roughness: float = 0.12,
            gravity: float = 9.81, seconds: float = 8.0, quality: str = "fast", trajectory_file: str = "", seed: int = 0,
            width: int = 0, height: int = 0, max_frames: int = 0, make_glb: bool = True, make_blend: bool = False, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        if quality not in ("fast", "cinematic"):
            return s.finish("quality must be 'fast' or 'cinematic'.", success=False)
        if not (0.5 <= gravity <= 40 and 0 <= roughness <= 0.6 and 1 <= seconds <= 30):
            return s.finish("Out of range: gravity 0.5-40, roughness 0-0.6, seconds 1-30.", success=False)

        replay_dir = s.exp.dir / "replay_data"
        info: dict[str, Any] = {}
        if source == "trajectory_file":
            manifest = Path(trajectory_file)
            if not manifest.is_absolute():
                manifest = s.exp.dir / manifest
            try:
                manifest = manifest.resolve()
                manifest.relative_to(Path(ctx.project.dir).resolve())     # only files inside this project
            except ValueError:
                return s.finish("trajectory_file must be a file inside this project (for example under the experiment's replay_data/).", success=False)
            if not manifest.is_file():
                return s.finish(f"trajectory_file not found: {manifest.name}", success=False)
        elif source == "creature_gait":
            try:
                morph = Morphology.from_dict(json.loads(morphology_json)) if morphology_json else Morphology()
            except (json.JSONDecodeError, ValueError, TypeError) as exc:
                return s.finish(f"morphology_json invalid: {exc}", success=False)
            s.phase("Recording Physics", f"MuJoCo rollout: {morph.n_legs}-legged body, roughness {roughness}, gravity {gravity:g}")
            env = LocomotionEnv(morph, rough=roughness, seed=seed + 5000, gravity=gravity, horizon_s=seconds)
            roll = env.rollout_gait(record_traj=True)
            traj = roll["trajectory"]
            if traj["manifest"]["frames"] < 10:
                return s.finish("The creature fell immediately, so there is nothing worth filming. Try a flatter terrain or another body.", success=False)
            if roll["fallen"] and traj["manifest"]["frames"] / max(traj["manifest"].get("fps", 25), 1) < 2.5:
                s.progress("The creature fell after under 2.5 s, so the clip will be short.")
            manifest = save_trajectory(traj, replay_dir)
            info = {"distance_m": roll["distance"], "fell": roll["fallen"], "morphology": morph.describe()}
            s.record("replay", morph.describe(), "gait", {"roughness": roughness, "gravity": gravity, "seconds": seconds},
                     {"distance_m": roll["distance"], "frames": traj["manifest"]["frames"]}, seed=seed, stage="evaluation")
        else:
            return s.finish("source must be 'creature_gait' or 'trajectory_file'.", success=False)

        s.phase("Blender Render", f"{quality} quality; this is the slow step")
        if quality == "cinematic" and not max_frames:
            max_frames = 150          # keeps path-traced renders tractable; lowers playback fps to keep real-time speed
        args = {"manifest_path": str(manifest), "out_dir": str(s.exp.artifacts_dir), "quality": quality, "width": width,
                "height": height, "max_frames": max_frames, "stills": True, "make_glb": make_glb, "make_blend": make_blend,
                "label": ""}
        d = None
        if quality == "cinematic":
            from tools.compute import decide_compute, run_cloud_job
            if decide_compute(
                ctx,
                job_label="Cinematic Blender replay render",
                est_local_desc="Path-traced Cycles rendering can take minutes locally.",
                requires_gpu=True,
            ) == "cloud":
                rel_manifest = manifest.relative_to(s.exp.dir).as_posix() if manifest.is_relative_to(s.exp.dir) else f"replay_data/{manifest.name}"
                cloud_res = run_cloud_job(
                    ctx,
                    exp_dir=s.exp.dir,
                    artifacts_dir=s.exp.artifacts_dir,
                    job_type="bpy_render_replay",
                    manifest={"render_args": {k: v for k, v in args.items() if k not in ("manifest_path", "out_dir")}, "replay_manifest_rel": rel_manifest},
                    input_dirs={Path(rel_manifest).parent.as_posix(): manifest.parent},
                    step_label="Blender Cycles Replay",
                )
                if cloud_res.get("ok"):
                    mp4_fallback = next((f for f in cloud_res.get("files", []) if str(f).lower().endswith(".mp4")), "cinematic.mp4")
                    d = (cloud_res.get("result") or {}).get("data") or {"video": mp4_fallback, "artifacts": cloud_res.get("files", []), "engine": "CYCLES (Cloud)", "frames": max_frames or 150, "fps": 24, "resolution": [width or 1280, height or 720], "seconds": 0.0}
                elif cloud_res.get("cancelled"):
                    return s.finish("Blender render cancelled by user.", success=False, motion_recorded=True)
                else:
                    s.progress(f"Cloud render fell back to local device: {cloud_res.get('error', 'error')}")
        if d is None:
            from shape_tools.runner import run_bpy
            res = run_bpy(f"from shape_tools.replay import render_replay\nemit(render_replay(**{args!r}))\n",
                          cwd=s.exp.dir, timeout=900 if quality == "fast" else 3600)
            if not res["ok"] or not res.get("data"):
                err = (res.get("error") or res.get("stderr") or "")[-600:]
                hint = " Blender (bpy) is not available in this runtime." if "No module named 'bpy'" in err else ""
                return s.finish(f"Blender render failed.{hint} {err}".strip(), success=False, motion_recorded=True)
            d = res["data"]
        for name in d.get("artifacts", []):
            s._note(name)
        if not d.get("video"):
            return s.finish("Render finished but no video was produced: " + "; ".join(d.get("warnings", [])), success=False,
                            artifacts_partial=d.get("artifacts", []))
        s.save_json("cinematic_replay.json", {"quality": quality, "engine": d["engine"], "frames": d["frames"], "fps": d["fps"],
                                              "resolution": d["resolution"], "render_seconds": d["seconds"], "source": source,
                                              "physics": "MuJoCo (Blender renders only)", **info, "warnings": d.get("warnings", [])})
        extra = f" Distance walked {info['distance_m']:.1f} m." if "distance_m" in info else ""
        warn = f" Warnings: {'; '.join(d['warnings'])}." if d.get("warnings") else ""
        return s.finish(f"Rendered {d['frames']} frames at {d['resolution'][0]}x{d['resolution'][1]} with {d['engine']} in {d['seconds']:.0f} s.{extra} "
                        f"Physics is MuJoCo's; Blender only renders it.{warn}", video=d["video"], engine=d["engine"],
                        keep_headline=(source == "trajectory_file"))      # a film of an earlier study must not replace that study's finding

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def render_cinematic_replay(source: str = "creature_gait", morphology_json: str = "", roughness: float = 0.12,
                                    gravity: float = 9.81, seconds: float = 8.0, quality: str = "fast", trajectory_file: str = "",
                                    seed: int = 0, width: int = 0, height: int = 0, max_frames: int = 0,
                                    make_glb: bool = True, make_blend: bool = False) -> str:
            """Film a walking creature simulation as a Blender video with follow camera, sky and shadows.

            Args:
                source: 'creature_gait' (record a new rollout) or 'trajectory_file' (re-render one recorded earlier).
                morphology_json: Optional JSON body (n_legs, body_len, thigh, shin, gear, ...) such as the 'winner' from run_creature_morphology.
                roughness: Terrain relief in metres (0 flat to 0.6).
                gravity: Gravity in m/s^2 (Earth 9.81, Mars 3.71, Moon 1.62).
                seconds: Length of the simulated walk (1-30 s).
                quality: 'fast' (about a minute) or 'cinematic' (path-traced, much slower).
                trajectory_file: For source='trajectory_file', path to the trajectory .json (relative to the experiment folder).
                seed: Terrain seed.
                width: Video width in pixels (0 = default for the quality).
                height: Video height in pixels (0 = default).
                max_frames: Cap on rendered frames (0 = all for fast, 150 for cinematic).
                make_glb: Also export an animated .glb 3D model.
                make_blend: Also save the .blend scene.
            """
            return json.dumps(wf.run(ctx, source=source, morphology_json=morphology_json, roughness=roughness, gravity=gravity,
                                     seconds=seconds, quality=quality, trajectory_file=trajectory_file, seed=seed, width=width,
                                     height=height, max_frames=max_frames, make_glb=make_glb, make_blend=make_blend), indent=2)
        return render_cinematic_replay
