"""Robot course kit workflow: a humanoid walks a course (MuJoCo + trained walk skill), filmed in Blender."""

from __future__ import annotations

import json
from typing import Any, Callable

from kernel.lab.trajectory import save_trajectory
from ._lab import Session
from .base import BaseWorkflow, WorkflowContext

COURSES = ("straight", "turns", "slalom", "ruins", "debris")


class RobotCourseWorkflow(BaseWorkflow):
    routing = "A humanoid robot walking, racing, turning or weaving through gates, ruins with walls and rubble, or falling debris, filmed in Blender, optionally as a training story (first attempts, learning, trained walker)"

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
            "with a follow camera, sky and shadows. Arenas: straight, turns, slalom, ruins (broken walls, rocks, rubble, kerbs), debris "
            "(boxes dropping near the path). story=True films the robot at three moments of its training, side by side in time. "
            "Physics is MuJoCo's, Blender renders it."
        )

    @property
    def kind(self) -> str:
        return "visual_sim"

    def run(self, ctx: WorkflowContext, course: str = "straight", seconds: float = 30.0, speed: float = 1.0, seed: int = 0,
            quality: str = "fast", width: int = 0, height: int = 0, max_frames: int = 0, make_glb: bool = True, story: bool = False, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        if course not in COURSES:
            return s.finish(f"course must be one of {', '.join(COURSES)}.", success=False)
        if story:
            return self._story(s, course, speed, seed, quality, width, height, max_frames)
        if quality not in ("fast", "cinematic") or not (3 <= seconds <= 90) or not (0.5 <= speed <= 1.1):
            return s.finish("Use quality 'fast' or 'cinematic', seconds 3-90, speed 0.5-1.1.", success=False)

        from kits.robot.course import run_course
        s.phase("Recording Physics", f"humanoid on the {course} course, up to {seconds:g} s")
        res = run_course(course, seconds=seconds, seed=seed, speed=speed)
        s.figure("robot_result.png", lambda ax: _card(ax, course, res), title=f"Humanoid on the {course} arena")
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
        s.record("robot", {"skill": "walk"}, course, {"seconds": seconds, "speed": speed}, info, seed=seed, stage="evaluation")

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

    def _story(self, s, course, speed, seed, quality, width, height, max_frames):
        import shutil
        import subprocess

        from kits.robot import story as kit_story
        from kits.robot.course import run_course
        from shape_tools.film import film_trajectory

        data = kit_story.load_checkpoints()
        s.figure("robot_training_curve.png", lambda ax: (ax.plot([c["generation"] for c in data["curve"]], [c["best"] for c in data["curve"]], label="best"),
                                                         ax.plot([c["generation"] for c in data["curve"]], [c["mean"] for c in data["curve"]], label="population mean"), ax.legend()),
                 title="Learning to walk (CMA-ES): score per generation", xlabel="generation", ylabel="score")
        clips, rows = [], []
        s.plan({"Recording Physics": 1.0, "Blender Render": 5.0})
        s.phase("Recording Physics", "the robot at three stages of training")
        for i, cp in enumerate(data["checkpoints"]):
            s.progress(f"Recording: {cp['label']}", i / len(data["checkpoints"]))
            res = run_course(course, seconds=40.0 if i else 12.0, seed=seed, speed=speed, params=cp["params"])
            outcome = "finished the course" if res["finished"] else (f"fell after {res['fell_at']:.1f} s" if res["fell_at"] else "ran out of time")
            rows.append([cp["label"], outcome, round(res["distance"], 1)])
            if res["trajectory"]["manifest"]["frames"] < 8:
                continue
            if i == 0:
                s.phase("Blender Render", f"filming each stage ({quality})")
            s.progress(f"Filming: {cp['label']}", i / len(data["checkpoints"]))
            out = film_trajectory(s, res["trajectory"], quality=quality, width=width, height=height, max_frames=max_frames or (50 if quality == "fast" else 120),
                                  video_name=f"story_{i}.mp4", data_dir=f"replay_story_{i}")
            if out["ok"]:
                clips.append((cp["label"], outcome, out["video"]))
            s.check_cancel()
        s.save_table("robot_story.md", ["stage", "outcome", "distance (m)"], rows, title=f"{course} arena")
        video = None
        if clips and shutil.which("ffmpeg"):
            import matplotlib
            font = str(__import__("pathlib").Path(matplotlib.get_data_path()) / "fonts" / "ttf" / "DejaVuSans.ttf")
            art = s.exp.artifacts_dir
            parts = []
            for i, (label, outcome, name) in enumerate(clips):
                titled = art / f"story_titled_{i}.mp4"
                text = f"{label}: {outcome}".replace(":", "\\:").replace("'", "")
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(art / name), "-vf", f"drawtext=fontfile={font}:text={text}:x=24:y=24:fontsize=26:fontcolor=white:box=1:boxcolor=black@0.55:boxborderw=10",
                                "-c:v", "libx264", "-pix_fmt", "yuv420p", str(titled)], check=True)
                parts.append(titled)
            listing = art / "story_list.txt"
            listing.write_text("".join(f"file '{p.name}'\n" for p in parts))
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", str(art / "robot_story.mp4")], check=True)
            s._note("robot_story.mp4"); video = "robot_story.mp4"
        s.record("robot", {"skill": "checkpoints"}, course, {"story": True}, {r[0]: r[2] for r in rows}, seed=seed, stage="evaluation")
        text = "; ".join(f"{r[0]}: {r[1]} ({r[2]} m)" for r in rows)
        return s.finish(f"Training story on the {course} arena. {text}.", video=video, stages=rows)

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_robot_course(course: str = "straight", seconds: float = 30.0, speed: float = 1.0, seed: int = 0,
                             quality: str = "fast", width: int = 0, height: int = 0, max_frames: int = 0, make_glb: bool = True, story: bool = False) -> str:
            """Run a humanoid robot along a course and film it in Blender.

            Args:
                course: 'straight', 'turns', 'slalom', 'ruins' or 'debris'.
                seconds: Longest time to simulate (3-90 s).
                speed: Walking pace, 0.5 to 1.1.
                seed: Course seed.
                quality: 'fast' or 'cinematic' (path traced, slow).
                width: Video width in pixels (0 = default).
                height: Video height in pixels (0 = default).
                max_frames: Cap on rendered frames (0 = all for fast, 150 for cinematic).
                make_glb: Also export an animated .glb.
                story: Film the robot at three moments of its training (first attempts, learning, trained) instead of one run.
            """
            return json.dumps(wf.run(ctx, course=course, seconds=seconds, speed=speed, seed=seed, quality=quality, width=width,
                                     height=height, max_frames=max_frames, make_glb=make_glb, story=story), indent=2, default=str)
        return run_robot_course


def _card(ax, course, res):
    """Result card: distance, time, outcome and gates."""
    ax.axis("off")
    outcome = "finished" if res["finished"] else (f"fell at {res['fell_at']:.1f} s" if res["fell_at"] else "ran out of time")
    lines = [("Outcome", outcome), ("Distance", f"{res['distance']:.1f} m"), ("Time", f"{res['time']:.1f} s"), ("Gates passed", f"{res['progress']:.0f} / {res['gates']}")]
    for i, (k, v) in enumerate(lines):
        ax.text(0.02, 0.85 - i * 0.22, k, fontsize=11, color="#667", transform=ax.transAxes)
        ax.text(0.45, 0.85 - i * 0.22, v, fontsize=15, weight="bold", transform=ax.transAxes)
