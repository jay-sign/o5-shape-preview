"""Unified headless runner executed on the Remote Worker or inside a Kaggle kernel."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from typing import Any, Callable


def _write_progress(progress_file: Path | None, **fields: Any) -> None:
    if progress_file is None:
        return
    try:
        progress_file.write_text(json.dumps(fields, default=str), encoding="utf-8")
    except Exception:
        pass


def _enable_blender_gpu(scene: Any) -> str:
    """Configure Blender Cycles for CUDA/OPTIX/HIP when available on the worker."""
    try:
        import bpy
        prefs = bpy.context.preferences.addons.get("cycles")
        if prefs:
            cp = prefs.preferences
            for backend in ("OPTIX", "CUDA", "HIP", "METAL"):
                try:
                    cp.compute_device_type = backend
                    cp.get_devices()
                    devs = [d for d in cp.devices if d.type != "CPU"]
                    if devs:
                        for d in cp.devices:
                            d.use = (d.type != "CPU")
                        scene.cycles.device = "GPU"
                        return backend
                except Exception:
                    continue
    except Exception:
        pass
    return "CPU"


def _run_bpy_render_replay(job_dir: Path, out_dir: Path, manifest: dict[str, Any], on_prog: Callable) -> dict[str, Any]:
    on_prog(phase="Blender Cycles", detail="Initializing replay render", progress=5)
    from shape_tools.replay import render_replay

    args = dict(manifest.get("render_args") or {})
    rel_manifest = str(manifest.get("replay_manifest_rel") or "replay_data/run.json")
    manifest_path = (job_dir / rel_manifest).resolve()
    if not manifest_path.is_relative_to(job_dir.resolve()):
        raise ValueError(f"Unsafe replay_manifest_rel path: {rel_manifest!r}")
    args["manifest_path"] = str(manifest_path)
    args["out_dir"] = str(out_dir)

    on_prog(phase="Blender Cycles", detail="Rendering frames on cloud worker", progress=15)
    data = render_replay(**args)
    on_prog(phase="Blender Cycles", detail="Finalizing media outputs", progress=95)
    return {"ok": bool(data and data.get("video")), "data": data}


def _run_bpy_render_blend(job_dir: Path, out_dir: Path, manifest: dict[str, Any], on_prog: Callable) -> dict[str, Any]:
    import bpy

    blend_rel = str(manifest.get("blend_rel") or "animated_physics_scene.blend")
    blend_path = (job_dir / blend_rel).resolve()
    frames = int(manifest.get("frames") or 120)
    fps = int(manifest.get("fps") or 24)
    video_name = str(manifest.get("video_name") or "simulation_preview.mp4")
    keep = list(manifest.get("keep_stills") or [])

    bpy.ops.wm.open_mainfile(filepath=str(blend_path))
    scene = bpy.context.scene
    device_used = _enable_blender_gpu(scene)
    scene.render.image_settings.file_format = "PNG"

    frames_dir = job_dir / "_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    keep_map = {int(f): str(name) for f, name in keep}
    kept: list[str] = []
    started = time.time()

    for f in range(1, frames + 1):
        frame_path = frames_dir / f"frame_{f:04d}.png"
        scene.frame_set(f)
        scene.render.filepath = str(frame_path)
        bpy.ops.render.render(write_still=True)
        if f in keep_map and frame_path.is_file():
            shutil.copy2(frame_path, out_dir / keep_map[f])
            kept.append(keep_map[f])
        eta = (time.time() - started) / max(f, 1) * (frames - f)
        on_prog(
            phase=f"Cloud Render ({device_used})",
            detail=f"Frame {f}/{frames}" + (f", ~{int(eta)}s left" if f > 2 and eta > 3 else ""),
            progress=min(94, max(2, int(f / max(frames, 1) * 94))),
            eta_s=int(eta) if f > 2 else None,
        )

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

    video = None
    out_video = out_dir / video_name
    cmd = [
        ffmpeg, "-y", "-nostdin", "-hide_banner", "-loglevel", "warning",
        "-framerate", str(fps), "-start_number", "1",
        "-i", str(frames_dir / "frame_%04d.png"),
        "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out_video),
    ]
    subprocess.run(cmd, stdin=subprocess.DEVNULL, check=True)
    if out_video.is_file():
        video = video_name
    shutil.rmtree(frames_dir, ignore_errors=True)
    return {"ok": bool(video), "video": video, "stills": kept, "device": device_used}


def _run_rl_train(job_dir: Path, out_dir: Path, manifest: dict[str, Any], on_prog: Callable) -> dict[str, Any]:
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from agentforge import AutoMuJoCoEnv, DomainRandomizationConfig, PointNavigation, RLTask, record_rollout_replay

    task = str(manifest.get("task") or "point_navigation")
    algo = str(manifest.get("algorithm") or "PPO")
    timesteps = int(manifest.get("timesteps") or 20000)
    seed = int(manifest.get("seed") or 0)
    use_sac = algo.lower() == "sac"
    device = "cpu"
    try:
        import torch
        if torch.cuda.is_available():
            device = "cuda"
    except ImportError:
        pass

    on_prog(phase=f"Cloud RL ({device})", detail=f"Training {algo} on {task} ({timesteps} steps)", progress=15)
    if task == "project_world":
        world_xml = (job_dir / "world" / "world.xml")
        if not world_xml.is_file():
            world_xml = job_dir / "world.xml"
        dr = DomainRandomizationConfig(randomize_friction=True, randomize_damping=True)
        factory = lambda: AutoMuJoCoEnv(world_xml, action_repeat=2, max_episode_steps=160, domain_randomization=dr)
    else:
        factory = lambda: PointNavigation()

    t_cfg = {} if use_sac else {"device": device}
    rl_task = RLTask(task, factory)
    trained = rl_task.train(algorithm=algo, total_timesteps=timesteps, seed=seed, trainer_config=t_cfg)

    on_prog(phase="Evaluating policy", detail="Running held-out seeds", progress=80)
    seeds = [1000 + i for i in range(6 if task == "project_world" else 20)]
    ev = rl_task.evaluate(trained.policy, seeds=seeds).summary
    returns = list(getattr(trained, "history", {}).get("returns", []))
    if returns:
        k = max(1, len(returns) // 100)
        smooth = [float(np.mean(returns[max(0, i - k):i + 1])) for i in range(len(returns))]
        fig, ax = plt.subplots(figsize=(7.5, 4.2), dpi=140)
        ax.plot(smooth, color="#2563eb", linewidth=2.0)
        ax.set_title(f"{algo} learning curve ({task})", loc="left")
        ax.set_xlabel("episode")
        ax.set_ylabel("return (smoothed)")
        for sname in ("top", "right"):
            ax.spines[sname].set_visible(False)
        fig.tight_layout()
        fig.savefig(out_dir / "rl_learning_curve.png")
        plt.close(fig)

    if task == "project_world":
        eval_env = factory()
        try:
            record_rollout_replay(eval_env, trained.policy, out_dir / "rl_mujoco_replay.html", max_steps=150, seed=seed)
        finally:
            eval_env.close()

    try:
        trained.policy.save(str(out_dir / "rl_policy"))
    except Exception:
        pass

    return {"ok": True, "evaluation": ev, "algorithm": algo, "device": device}


def _install_sandbox_guard(job_dir: Path, out_dir: Path) -> None:
    """Load tools/script_guard.py directly without importing the heavyweight tools/__init__.py barrel."""
    import importlib.util

    guard_path = Path(__file__).resolve().parents[1] / "script_guard.py"
    spec = importlib.util.spec_from_file_location("_o5_script_guard", guard_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not locate script_guard.py at {guard_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.install_guard([str(job_dir), str(out_dir)])


def _run_experiment_exec(job_dir: Path, out_dir: Path, manifest: dict[str, Any], on_prog: Callable) -> dict[str, Any]:
    on_prog(phase="Cloud Sweep", detail="Executing evaluations in sandbox", progress=10)
    from kernel.execution import Evaluation, ExecutionBudget, execute

    sim_path = job_dir / "simulation.py"
    raw_evals = json.loads((job_dir / "evaluations.json").read_text(encoding="utf-8"))
    evals = [
        Evaluation(
            candidate=item["candidate"],
            scenario=item["scenario"],
            seed=int(item["seed"]),
            candidate_id=str(item.get("candidate_id", "candidate")),
            scenario_id=str(item.get("scenario_id", "scenario")),
            stage=str(item.get("stage", "search")),
        )
        for item in raw_evals
    ]
    budget_raw = manifest.get("budget") or {}
    budget = ExecutionBudget(
        max_runs=budget_raw.get("max_runs"),
        max_wall_clock_s=budget_raw.get("max_wall_clock_s"),
    )
    world_xml = (job_dir / "world" / "world.xml")
    tmp_dir = job_dir / "_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    os.environ["O5_TEMP_DIR"] = str(tmp_dir)
    _install_sandbox_guard(job_dir, out_dir)
    records = execute(
        sim_path,
        job_dir,
        evals,
        budget=budget,
        world_xml_path=world_xml if world_xml.is_file() else None,
    )
    runs_file = job_dir / "runs.jsonl"
    if runs_file.is_file():
        shutil.copy2(runs_file, out_dir / "runs.jsonl")
    job_art = job_dir / "artifacts"
    if job_art.is_dir():
        for p in job_art.rglob("*"):
            if p.is_file():
                rel = p.relative_to(job_art)
                dst = out_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, dst)
    on_prog(phase="Cloud Sweep", detail="Completed evaluations", progress=95)
    return {"ok": True, "count": len(records)}


def run_job(job_dir: Path, out_dir: Path, progress_file: Path | None = None) -> dict[str, Any]:
    """Dispatch one packaged cloud compute job inside ``job_dir`` into ``out_dir``."""
    job_dir = Path(job_dir).resolve()
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((job_dir / "manifest.json").read_text(encoding="utf-8"))
    job_type = str(manifest.get("job_type") or "")

    def on_prog(**kw):
        _write_progress(progress_file, **kw)

    handlers = {
        "bpy_render_replay": _run_bpy_render_replay,
        "bpy_render_blend": _run_bpy_render_blend,
        "rl_train": _run_rl_train,
        "experiment_exec": _run_experiment_exec,
    }
    fn = handlers.get(job_type)
    if fn is None:
        return {"ok": False, "error": f"Unknown job_type: {job_type}"}
    return fn(job_dir, out_dir, manifest, on_prog)


if __name__ == "__main__":
    j_dir = Path(sys.argv[1])
    o_dir = Path(sys.argv[2])
    p_file = Path(sys.argv[3]) if len(sys.argv) > 3 else None
    result = run_job(j_dir, o_dir, progress_file=p_file)
    print(json.dumps(result, default=str))
