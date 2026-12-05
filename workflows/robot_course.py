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
    kit = "robot"   # the kit this workflow's own agent works from (playbook, references, check)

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
        arena = None
        if course not in COURSES:
            from kits import robot as _kit
            spec, note = _kit.KIT.preset(ctx.project, f"arena_{course}")
            if not spec:
                have = [r["name"][6:] for r in _kit.KIT.references(ctx.project) if r["name"].startswith("arena_")]
                return s.refuse(f"course must be one of {', '.join(COURSES)}" + (f", or one of your arenas: {', '.join(have)}" if have else "")
                                + (f". {note}" if note else ". To use your own arena, save it as references/arena_<name>.json (see the robot playbook)."), kit="robot")
            from kits.robot.course import custom_arena
            try:
                arena = custom_arena(spec, course)
            except ValueError as exc:
                return s.refuse(f"arena_{course}.json cannot be used: {exc}", kit="robot")
        if story:
            return self._story(s, course, speed, seed, quality, width, height, max_frames)
        if quality not in ("fast", "cinematic") or not (3 <= seconds <= 90) or not (0.5 <= speed <= 1.1):
            return s.refuse("Use quality 'fast' or 'cinematic', seconds 3-90, speed 0.5-1.1.", kit="robot")

        from kits.robot.course import run_course
        from kits.robot.humanoid import custom_body
        body_xml, body_note = custom_body(ctx.project)
        s.plan({"Recording Physics": 1.0, "Blender Render": 25.0 if quality == "fast" else 300.0})
        s.phase("Recording Physics", f"humanoid on the {course} course, up to {seconds:g} s")
        res = run_course(course, seconds=seconds, seed=seed, speed=speed, arena=arena, body_xml=body_xml)
        s.figure("robot_result.png", lambda ax: _card(ax, course, res), title=f"Humanoid on the {course} arena")
        traj = res["trajectory"]
        frames = traj["manifest"]["frames"]
        if frames < 10:
            return s.finish("The robot fell at the start line; try speed 0.8.", success=False)
        from kits import robot as _robot_kit
        qc = _robot_kit.KIT.run_check(res)
        if qc["issues"]:
            s.progress("Quality check: " + "; ".join(qc["issues"]))
        info = {"course": course, "distance_m": round(res["distance"], 2), "finished": res["finished"],
                "fell_at_s": res["fell_at"], "check": qc, "duration_s": round(frames / traj["manifest"]["fps"], 2)}
        s.record("robot", {"skill": "walk"}, course, {"seconds": seconds, "speed": speed}, info, seed=seed, stage="evaluation")

        s.check_cancel()          # a stop here keeps everything made so far and skips the long render
        s.phase("Blender Render", f"{quality} quality")
        from shape_tools.film import film_trajectory
        d = film_trajectory(s, traj, quality=quality, width=width, height=height, max_frames=max_frames, make_glb=make_glb, kit="robot")
        if not d["ok"]:
            return s.finish(f"Blender render failed. {d.get('error', '')}".strip(), success=False, **info)
        s.save_json("robot_course.json", {**info, "engine": d["engine"], "frames": d["frames"], "resolution": d["resolution"],
                                          "physics": "MuJoCo (Blender renders only)", "skill": "walk (CMA-ES)"})
        outcome = ("finished the course" if res["finished"] else
                   (f"fell after {res['fell_at']:.1f} s" if res["fell_at"] else "reached the time limit"))
        s.headline([(f"{info['distance_m']} m", "walked"), (f"{info['duration_s']} s", "on the course"), ("yes" if res["finished"] else "no", "finished the course")])
        return s.finish(f"The humanoid {outcome} on the {course} course: {info['distance_m']} m in {info['duration_s']} s. "
                        f"Rendered {d['frames']} frames with {d['engine']}." + (f" {body_note}" if body_note else ""), video=d.get("video"), **info)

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
            out = film_trajectory(s, res["trajectory"], quality=quality, width=width, height=height, max_frames=max_frames, kit="robot",
                                  video_name=f"story_{i}.mp4", data_dir=f"replay_story_{i}")
            if out["ok"]:
                clips.append((cp["label"], outcome, out["video"]))
            s.check_cancel()
        s.save_table("robot_story.md", ["stage", "outcome", "distance (m)"], rows, title=f"{course} arena")
        video = None
        if clips and shutil.which("ffmpeg"):
            from pathlib import Path
            import matplotlib
            cand_fonts = [
                Path(__file__).resolve().parents[1] / "libs" / "o5_studio" / "o5_studio" / "assets" / "fonts" / "Figtree" / "Figtree-600.ttf",
                Path(matplotlib.get_data_path()) / "fonts" / "ttf" / "DejaVuSans.ttf",
            ]
            font = next((str(p) for p in cand_fonts if p.is_file()), str(cand_fonts[-1]))
            font_esc = font.replace("\\", "/").replace(":", "\\:")
            art = s.exp.artifacts_dir
            parts = []
            for i, (label, outcome, name) in enumerate(clips):
                titled = art / f"story_titled_{i}.mp4"
                text = f"{label}: {outcome}".replace("\\", "/").replace(":", "\\:").replace("'", "")
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(art / name), "-vf", f"drawtext=fontfile='{font_esc}':text='{text}':x=24:y=24:fontsize=26:fontcolor=white:box=1:boxcolor=black@0.55:boxborderw=10",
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
