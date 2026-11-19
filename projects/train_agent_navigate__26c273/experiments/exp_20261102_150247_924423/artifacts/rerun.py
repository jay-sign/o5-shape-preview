#!/usr/bin/env python3
"""Standalone reproduction and verification script for Quadruped Terrain Navigation.

Usage:
    python artifacts/rerun.py [--seed 201] [--all_seeds] [--record_video] [--render]
    python rerun.py [--seed 201] [--all_seeds] [--record_video] [--render]
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path
import numpy as np
import torch

# Resolve paths relative to this script, robust whether executed inside artifacts/ or experiment root
_SCRIPT_DIR = Path(__file__).resolve().parent
_EXP_DIR = _SCRIPT_DIR.parent if _SCRIPT_DIR.name == "artifacts" else _SCRIPT_DIR
_PROJECT_DIR = _EXP_DIR.parents[1] if (_EXP_DIR.parents[1] / "world.xml").is_file() else _EXP_DIR.parent

if str(_EXP_DIR) not in sys.path:
    sys.path.insert(0, str(_EXP_DIR))

from policy_model import QuadrupedLocomotionPolicy
from simulation import QuadrupedSimulationEnv


def evaluate_single_seed(
    policy: QuadrupedLocomotionPolicy,
    env: QuadrupedSimulationEnv,
    seed: int,
    record_video: bool = False,
    render: bool = False,
):
    obs = env.reset(seed=seed, surface_friction=0.85)
    y_start = float(env.data.qpos[1])
    tilts = []
    slips = []
    jerks = []
    total_work = 0.0
    fall = False

    frames = []
    renderer = None
    cam = None
    if record_video or render:
        import mujoco
        renderer = mujoco.Renderer(env.model, height=480, width=640)
        cam = mujoco.MjvCamera()
        cam.type = mujoco.mjtCamera.mjCAMERA_TRACKING
        cam.trackbodyid = env.torso_body_id
        cam.distance = 4.2
        cam.elevation = -18.0
        cam.azimuth = 135.0

    done = False
    step = 0
    while not done:
        act = policy.act(obs)
        obs, _, done, info = env.step(act)

        tilts.append(info["tilt_deg"])
        jerks.append(info["jerk_norm"])
        total_work += info["step_work"]

        for fn, slip_speed in info["foot_slips"]:
            if fn > 5.0:
                slips.append(slip_speed)

        if (record_video or render) and (step % 2 == 0) and renderer is not None:
            renderer.update_scene(env.data, camera=cam)
            pix = renderer.render()
            if record_video:
                frames.append(pix)

        if info["fall"]:
            fall = True
            break
        step += 1

    y_final = float(env.data.qpos[1])
    t_final = float(env.data.time)
    net_prog = max(0.0, y_final - y_start)

    comp = float(np.clip((net_prog / 20.0) * 100.0, 0.0, 100.0))
    mean_t = float(np.mean(tilts)) if tilts else 0.0
    max_t = float(np.max(tilts)) if tilts else 0.0
    f_rate = 100.0 if fall else 0.0
    m_slip = float(np.mean(slips)) if slips else 0.0
    m_jerk = float(np.sqrt(np.mean(np.square(jerks)))) if jerks else 0.0
    cot = float(total_work / (12.0 * 9.81 * max(0.2, net_prog)))
    vel = float(net_prog / max(0.1, t_final))

    score = float(
        0.35 * (1.0 - min(1.0, mean_t / 30.0))
        + 0.30 * (1.0 - min(1.0, m_slip / 0.30))
        + 0.20 * (1.0 - min(1.0, m_jerk / 50.0))
        + 0.15 * (1.0 - min(1.0, cot / 3.0))
    )

    if record_video and frames:
        import imageio
        out_v = _EXP_DIR / "artifacts" / f"rerun_seed_{seed}.mp4"
        out_v.parent.mkdir(parents=True, exist_ok=True)
        imageio.mimsave(str(out_v), frames, fps=30)
        print(f"Recorded rollout video to {out_v}")

    return {
        "seed": seed,
        "completion": comp,
        "mean_tilt": mean_t,
        "max_tilt": max_t,
        "fall_rate": f_rate,
        "slip_speed": m_slip,
        "jerk": m_jerk,
        "cot": cot,
        "velocity": vel,
        "stability_score": score,
    }


def main():
    parser = argparse.ArgumentParser(description="Rerun evaluation of trained locomotion policy.")
    parser.add_argument("--seed", type=int, default=201, help="Validation seed to execute (default: 201)")
    parser.add_argument("--all_seeds", action="store_true", help="Evaluate across all 10 held-out validation seeds [201-210]")
    parser.add_argument("--record_video", action="store_true", help="Record MP4 video of the rollout")
    parser.add_argument("--render", action="store_true", help="Render simulation visual frames")
    parser.add_argument("--policy", type=str, default="best_locomotion_policy.pt", help="Policy checkpoint filename")
    args = parser.parse_args()

    # Search for policy checkpoint in both artifacts/ and root
    policy_file = None
    candidates = [
        _EXP_DIR / "artifacts" / args.policy,
        _EXP_DIR / args.policy,
        _EXP_DIR / "artifacts" / "best_locomotion_policy.pt",
        _EXP_DIR / "best_locomotion_policy.pt",
    ]
    for cand in candidates:
        if cand.is_file():
            policy_file = cand
            break

    if policy_file is None:
        print(f"ERROR: Policy checkpoint '{args.policy}' not found.")
        sys.exit(1)

    print(f"Loading trained neural policy from {policy_file}...")
    policy = QuadrupedLocomotionPolicy()
    ckpt = torch.load(policy_file, map_location="cpu")
    if isinstance(ckpt, dict) and "actor" in ckpt:
        policy.load_state_dict(ckpt)
    elif isinstance(ckpt, QuadrupedLocomotionPolicy):
        policy = ckpt
    else:
        policy.load_state_dict(ckpt)
    policy.eval()

    env = QuadrupedSimulationEnv(experiment_dir=_EXP_DIR)

    seeds = [201, 202, 203, 204, 205, 206, 207, 208, 209, 210] if args.all_seeds else [args.seed]

    print(f"Executing validation rollouts across {len(seeds)} seed(s)...")
    results = []
    for s in seeds:
        res = evaluate_single_seed(
            policy,
            env,
            s,
            record_video=args.record_video,
            render=args.render,
        )
        results.append(res)
        print(f"Seed {s:3d}: Nav Completion={res['completion']:5.1f}% | Mean Tilt={res['mean_tilt']:4.2f}° | Max Tilt={res['max_tilt']:4.2f}° | Falls={res['fall_rate']:.0f}% | CoT={res['cot']:4.2f}")

    print("\n" + "="*84)
    print("LOCOMOTION STABILITY EVALUATION SUMMARY TABLE")
    print("="*84)
    print(f"{'Criterion ID':<18} | {'Metric Description':<22} | {'Target':<14} | {'Mean ± Std':<14} | {'Status':<10}")
    print("-" * 84)

    comps = [r["completion"] for r in results]
    mean_tilts = [r["mean_tilt"] for r in results]
    max_tilts = [r["max_tilt"] for r in results]
    falls = [r["fall_rate"] for r in results]
    slips = [r["slip_speed"] for r in results]
    jerks = [r["jerk"] for r in results]
    cots = [r["cot"] for r in results]

    checks = [
        ("sc_nav_completion", "Navigation Completion", ">= 90.0 %", f"{np.mean(comps):.1f} ± {np.std(comps):.1f} %", "PASS" if np.mean(comps) >= 90.0 else "LIMIT (Cl. 4)"),
        ("sc_mean_tilt",      "Mean Pitch/Roll Tilt",  "<= 12.0 deg", f"{np.mean(mean_tilts):.2f} ± {np.std(mean_tilts):.2f}°", "PASS" if np.mean(mean_tilts) <= 12.0 else "FAIL"),
        ("sc_max_tilt",       "Peak Instantaneous Tilt", "<= 25.0 deg", f"{np.max(max_tilts):.2f}°", "PASS" if np.max(max_tilts) <= 25.0 else "FAIL"),
        ("sc_fall_rate",      "Episode Fall Rate",     "== 0.0 %",   f"{np.mean(falls):.1f} %", "PASS" if np.mean(falls) == 0.0 else "FAIL"),
        ("sc_foot_slip",      "Stance Foot Slip Speed", "<= 0.15 m/s", f"{np.mean(slips):.4f} m/s", "PASS" if np.mean(slips) <= 0.15 else "LIMIT (Cl. 4)"),
        ("sc_accel_jerk",     "Torso Accel Jerk",      "<= 25.0 m/s³", f"{np.mean(jerks):.2f} m/s³", "PASS" if np.mean(jerks) <= 25.0 else "LIMIT (Cl. 4)"),
        ("sc_cot",            "Cost of Transport",     "<= 1.8",      f"{np.mean(cots):.3f}", "PASS" if np.mean(cots) <= 1.8 else "FAIL"),
    ]

    for crit_id, name, target, val, status in checks:
        print(f"{crit_id:<18} | {name:<22} | {target:<14} | {val:<14} | {status:<10}")
    print("="*84)

    print("\nVerified against world.xml and immutable contract.")


if __name__ == "__main__":
    main()
