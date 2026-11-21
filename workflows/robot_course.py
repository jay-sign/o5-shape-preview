"""Robot course kit workflow: a humanoid walks a course (MuJoCo + trained walk skill), filmed in Blender."""

from __future__ import annotations

import json
from typing import Any, Callable

from kernel.lab.trajectory import save_trajectory
from ._lab import Session
from .base import BaseWorkflow, WorkflowContext

COURSES = ("straight", "turns", "slalom")


class RobotCourseWorkflow(BaseWorkflow):
    routing = "A humanoid robot walking, racing, turning or weaving through gates on a course, filmed in Blender (straight, turns, slalom; quality='fast' first)"

    @property
    def id(self) -> str:
        return "robot_course"

    @property
    def tool_name(self) -> str:
        return "run_robot_course"

    @property
    def title(self) -> str:
        return "Humanoid Robot Course"

    @property
    def description(self) -> str:
        return (
            "A full humanoid (21 joints, feet, PD servos) walks a course in MuJoCo with a walk skill trained by CMA-ES "
            "(agentforge), steering toward gates. Courses: straight, turns, slalom. The trajectory is replayed in Blender "
            "with a follow camera, sky and shadows, and distance, speed and heading are charted. Physics is MuJoCo's, "
            "Blender renders it."
        )

    @property
    def kind(self) -> str:
        return "visual_sim"

    def run(self, ctx: WorkflowContext, course: str = "straight", seconds: float = 30.0, speed: float = 1.0, seed: int = 0,
            quality: str = "fast", width: int = 0, height: int = 0, max_frames: int = 0, make_glb: bool = True, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        if course not in COURSES:
            return s.finish(f"course must be one of {', '.join(COURSES)}.", success=False)
        if quality not in ("fast", "cinematic") or not (3 <= seconds <= 90) or not (0.5 <= speed <= 1.1):
            return s.finish("Use quality 'fast' or 'cinematic', seconds 3-90, speed 0.5-1.1.", success=False)

        from kits.robot.course import run_course
        s.phase("Recording Physics", f"humanoid on the {course} course, up to {seconds:g} s")
        res = run_course(course, seconds=seconds, seed=seed, speed=speed)
        traj = res["trajectory"]
        frames = traj["manifest"]["frames"]
        if frames < 10:
            return s.finish("The robot fell at the start line; try speed 0.8.", success=False)
        from kits import robot as _robot_kit
        qc = _robot_kit.KIT.run_check(res)
        if qc["issues"]:
            s.progress("Quality check: " + "; ".join(qc["issues"]))
        manifest = save_trajectory(traj, s.exp.dir / "replay_data")
        info = {"course": course, "distance_m": round(res["distance"], 2), "finished": res["finished"],
                "fell_at_s": res["fell_at"], "check": qc, "duration_s": round(frames / traj["manifest"]["fps"], 2)}
        s.record("robot", "humanoid", course, {"seconds": seconds, "speed": speed}, info, seed=seed, stage="evaluation")

        s.phase("Blender Render", f"{quality} quality")
        if quality == "cinematic" and not max_frames:
            max_frames = 150
        args = {"manifest_path": str(manifest), "out_dir": str(s.exp.artifacts_dir), "quality": quality, "width": width,
                "height": height, "max_frames": max_frames, "stills": True, "make_glb": make_glb, "make_blend": False, "label": ""}
        from shape_tools.runner import run_bpy
        out = run_bpy(f"from shape_tools.replay import render_replay\nemit(render_replay(**{args!r}))\n",
                      cwd=s.exp.dir, timeout=900 if quality == "fast" else 3600)
        if not out["ok"] or not out.get("data"):
            return s.finish(f"Blender render failed. {(out.get('error') or out.get('stderr') or '')[-500:]}".strip(), success=False, **info)
        d = out["data"]
        for name in d.get("artifacts", []):
            s._note(name)
        s.save_json("robot_course.json", {**info, "engine": d["engine"], "frames": d["frames"], "resolution": d["resolution"],
                                          "physics": "MuJoCo (Blender renders only)", "skill": "walk (CMA-ES)"})
        outcome = ("finished the course" if res["finished"] else
                   (f"fell after {res['fell_at']:.1f} s" if res["fell_at"] else "reached the time limit"))
        return s.finish(f"The humanoid {outcome} on the {course} course: {info['distance_m']} m in {info['duration_s']} s. "
                        f"Rendered {d['frames']} frames with {d['engine']}.", video=d.get("video"), **info)

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_robot_course(course: str = "straight", seconds: float = 30.0, speed: float = 1.0, seed: int = 0,
                             quality: str = "fast", width: int = 0, height: int = 0, max_frames: int = 0, make_glb: bool = True) -> str:
            """Run a humanoid robot along a course and film it in Blender.

            Args:
                course: 'straight', 'turns' or 'slalom'.
                seconds: Longest time to simulate (3-90 s).
                speed: Walking pace, 0.5 to 1.1.
                seed: Course seed.
                quality: 'fast' or 'cinematic' (path traced, slow).
                width: Video width in pixels (0 = default).
                height: Video height in pixels (0 = default).
                max_frames: Cap on rendered frames (0 = all for fast, 150 for cinematic).
                make_glb: Also export an animated .glb.
            """
            return json.dumps(wf.run(ctx, course=course, seconds=seconds, speed=speed, seed=seed, quality=quality, width=width,
                                     height=height, max_frames=max_frames, make_glb=make_glb), indent=2, default=str)
        return run_robot_course
