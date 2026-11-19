"""Deterministic reproduction and policy rerun script for Quadruped Terrain Locomotion.

Evaluates the saved champion policy checkpoint across the declared 30-episode validation ensemble
(episodes 1 to 6 across seeds 201 to 205 with declared friction, CoM, and heading offsets).
Verifies reproducibility of reported metrics within the contract-mandated 2% margin.
Accepts standard options: --seed, --render, --record_video.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
import torch

_SCRIPT_DIR = Path(__file__).resolve().parent
_EXP_DIR = _SCRIPT_DIR.parent if _SCRIPT_DIR.name == "artifacts" else _SCRIPT_DIR
_PROJECT_DIR = _EXP_DIR.parents[1]

# Ensure local imports resolve without absolute machine paths
if str(_EXP_DIR) not in sys.path:
    sys.path.insert(0, str(_EXP_DIR))

from policy_model import QuadrupedLocomotionPolicy
from simulation import QuadrupedSimulationEnv, evaluate, _generate_candidate_action

# Declared 6 scenarios per validation seed from runs.jsonl
VALIDATION_SCENARIOS = [
    {"scenario_id": "ep1", "com_height_offset": -0.015, "heading_yaw_offset": -12.0, "surface_friction": 1.0},
    {"scenario_id": "ep2", "com_height_offset": -0.008, "heading_yaw_offset": -6.0, "surface_friction": 0.85},
    {"scenario_id": "ep3", "com_height_offset": 0.0, "heading_yaw_offset": 0.0, "surface_friction": 0.7},
    {"scenario_id": "ep4", "com_height_offset": 0.008, "heading_yaw_offset": 6.0, "surface_friction": 0.55},
    {"scenario_id": "ep5", "com_height_offset": 0.015, "heading_yaw_offset": 12.0, "surface_friction": 1.0},
    {"scenario_id": "ep6", "com_height_offset": -0.005, "heading_yaw_offset": -3.0, "surface_friction": 0.9},
]

# Benchmark reported reference metrics from answer.json for the 30-episode validation ensemble
ENSEMBLE_REFERENCE_METRICS = {
    "m_torso_pitch_variance": 0.009772,
    "m_torso_roll_variance": 0.015462,
    "m_fall_rate": 0.200000,
    "m_foot_slip_distance": 0.446624,
    "m_cot": 6.169687,
    "m_success_rate": 0.466667,
    "m_mean_velocity": 0.336421,
}


def load_reported_benchmarks(seeds: list[int]) -> dict[str, float]:
    """Load reported validation metrics from answer.json (ensemble) or runs.jsonl (subset)."""
    # If evaluating full ensemble (5 seeds), load directly from answer.json
    if len(seeds) >= 5:
        ans_file = _EXP_DIR / "answer.json"
        if ans_file.is_file():
            try:
                with open(ans_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                summary = data.get("paired_statistical_comparison", {}).get("metrics_summary", {})
                return {
                    "m_torso_pitch_variance": float(summary["m_torso_pitch_variance"]["winner_mean"]),
                    "m_torso_roll_variance": float(summary["m_torso_roll_variance"]["winner_mean"]),
                    "m_fall_rate": float(summary["m_fall_rate"]["winner_mean"]),
                    "m_foot_slip_distance": float(summary["m_foot_slip_distance"]["winner_mean"]),
                    "m_cot": float(summary["m_cot"]["winner_mean"]),
                    "m_success_rate": float(summary["m_success_rate"]["winner_mean"]),
                    "m_mean_velocity": float(summary["m_mean_velocity"]["winner_mean"]),
                }
            except Exception:
                pass
        return ENSEMBLE_REFERENCE_METRICS.copy()

    # For a subset of seeds (e.g. single seed specified via --seed), load corresponding records from runs.jsonl
    runs_file = _EXP_DIR / "runs.jsonl"
    if runs_file.is_file():
        try:
            records = [json.loads(line) for line in open(runs_file, encoding="utf-8") if line.strip()]
            subset_recs = [
                r for r in records
                if r.get("stage") == "validation"
                and r.get("candidate_id") == "c_stabilized_full_traversal_ppo"
                and "val_" in r.get("scenario_id", "")
                and r.get("seed") in seeds
            ]
            if subset_recs:
                return {
                    "m_torso_pitch_variance": float(np.mean([r["metrics"]["m_torso_pitch_variance"] for r in subset_recs])),
                    "m_torso_roll_variance": float(np.mean([r["metrics"]["m_torso_roll_variance"] for r in subset_recs])),
                    "m_fall_rate": float(np.mean([r["metrics"]["m_fall_rate"] for r in subset_recs])),
                    "m_foot_slip_distance": float(np.mean([r["metrics"]["m_foot_slip_distance"] for r in subset_recs])),
                    "m_cot": float(np.mean([r["metrics"]["m_cot"] for r in subset_recs])),
                    "m_success_rate": float(np.mean([r["metrics"]["m_success_rate"] for r in subset_recs])),
                    "m_mean_velocity": float(np.mean([r["metrics"]["m_mean_velocity"] for r in subset_recs])),
                }
        except Exception:
            pass

    return ENSEMBLE_REFERENCE_METRICS.copy()


def run_rendered_rollout(
    env: QuadrupedSimulationEnv,
    policy: QuadrupedLocomotionPolicy,
    seed: int,
    scenario: dict[str, Any],
    record_video: bool = False,
    output_path: Path | None = None,
) -> None:
    """Execute active offscreen rendering and optional MP4 video recording."""
    import mujoco
    import imageio

    obs = env.reset(
        seed=seed,
        surface_friction=float(scenario.get("surface_friction", 1.0)),
        lateral_push_force=float(scenario.get("lateral_push_force", 0.0)),
        heading_yaw_offset_deg=float(scenario.get("heading_yaw_offset", 0.0)),
        com_height_offset=float(scenario.get("com_height_offset", 0.0)),
    )

    renderer = mujoco.Renderer(env.model, height=480, width=640)
    cam = mujoco.MjvCamera()
    cam.type = mujoco.mjtCamera.mjCAMERA_TRACKING
    cam.trackbodyid = env.torso_body_id
    cam.distance = 3.6
    cam.elevation = -18.0
    cam.azimuth = 145.0

    frames: list[np.ndarray] = []
    freq = 4.0
    t_start = env.data.time
    done = False
    step = 0

    print(f"   [Render] Executing visual rollout (seed={seed}, fric={scenario.get('surface_friction', 1.0)})...")
    while not done and step < env.max_steps:
        phase = 2.0 * math.pi * freq * (env.data.time - t_start)
        act = _generate_candidate_action("c_stabilized_full_traversal_ppo", obs, phase, env, policy=policy)
        obs, _, done, info = env.step(act)
        step += 1

        if step % 2 == 0:  # 25 fps offscreen capture
            renderer.update_scene(env.data, camera=cam)
            pix = renderer.render()
            frames.append(pix)

    print(f"   [Render] Completed {len(frames)} rendered frames in {step} control steps (final y={env.data.qpos[1]:.2f}m, z={env.data.qpos[2]:.2f}m).")

    if record_video and output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        writer = imageio.get_writer(str(output_path), fps=25, codec="libx264", quality=8)
        for f in frames:
            writer.append_data(f)
        writer.close()
        print(f"   [Video] Saved rollout video recording to: {output_path.name}")


def run_verification(
    validation_seeds: list[int] = [201, 202, 203, 204, 205],
    render: bool = False,
    record_video: bool = False,
) -> dict[str, Any]:
    """Execute the validation suite and verify metric reproducibility within 2% margin."""
    print("=" * 78)
    print(" QUADRUPED LOCOMOTION STABILITY POLICY REPRODUCTION & VERIFICATION")
    print("=" * 78)

    ckpt_path = _EXP_DIR / "artifacts" / "best_policy.pt"
    if not ckpt_path.is_file():
        ckpt_path = _SCRIPT_DIR / "best_policy.pt"
    if not ckpt_path.is_file():
        raise FileNotFoundError(f"Policy checkpoint not found at {ckpt_path}")

    # Load PyTorch checkpoint
    policy = QuadrupedLocomotionPolicy.load(ckpt_path, device="cpu")
    print(f"Loaded policy checkpoint: {ckpt_path.name}")
    print(f"Model parameters: {sum(p.numel() for p in policy.parameters()):,}")

    reported_benchmarks = load_reported_benchmarks(validation_seeds)

    # Active offscreen rendering or video recording if requested
    if render or record_video:
        print("\n--- ACTIVE OFFSCREEN RENDERING ---")
        env_render = QuadrupedSimulationEnv(experiment_dir=_EXP_DIR, max_duration_s=35.0)
        vid_path = _EXP_DIR / "artifacts" / "rerun_rollout.mp4"
        run_rendered_rollout(
            env_render,
            policy,
            seed=validation_seeds[0],
            scenario=VALIDATION_SCENARIOS[0],
            record_video=record_video,
            output_path=vid_path if record_video else None,
        )
        print("---------------------------------\n")

    metrics_list: list[dict[str, Any]] = []
    total_episodes = len(validation_seeds) * len(VALIDATION_SCENARIOS)
    print(f"Executing {total_episodes}-episode validation suite (seeds: {validation_seeds}, 6 scenarios/seed):")
    print("-" * 78)

    ep_count = 0
    for seed in validation_seeds:
        for sc in VALIDATION_SCENARIOS:
            ep_count += 1
            sc_dict = {
                "com_height_offset": sc["com_height_offset"],
                "heading_yaw_offset": sc["heading_yaw_offset"],
                "surface_friction": sc["surface_friction"],
            }
            res = evaluate({"candidate_id": "c_stabilized_full_traversal_ppo"}, sc_dict, seed=seed, run=None)
            metrics_list.append(res)
            print(f" [{ep_count:2d}/{total_episodes:2d}] Seed {seed:3d} ({sc['scenario_id']}) | "
                  f"Pitch Var: {res['m_torso_pitch_variance']:.6f} rad² | "
                  f"Roll Var: {res['m_torso_roll_variance']:.6f} rad² | "
                  f"Slip: {res['m_foot_slip_distance']:.4f} m/m | "
                  f"CoT: {res['m_cot']:.3f} | Fall: {res['m_fall_rate']:.1f}")

    # Aggregate reproduced means
    agg_pitch_var = float(np.mean([m["m_torso_pitch_variance"] for m in metrics_list]))
    agg_roll_var = float(np.mean([m["m_torso_roll_variance"] for m in metrics_list]))
    agg_fall = float(np.mean([m["m_fall_rate"] for m in metrics_list]))
    agg_slip = float(np.mean([m["m_foot_slip_distance"] for m in metrics_list]))
    agg_cot = float(np.mean([m["m_cot"] for m in metrics_list]))
    agg_vel = float(np.mean([m["m_mean_velocity"] for m in metrics_list]))
    agg_succ = float(np.mean([m["m_success_rate"] for m in metrics_list]))

    reproduced_metrics = {
        "m_torso_pitch_variance": agg_pitch_var,
        "m_torso_roll_variance": agg_roll_var,
        "m_fall_rate": agg_fall,
        "m_foot_slip_distance": agg_slip,
        "m_cot": agg_cot,
        "m_success_rate": agg_succ,
        "m_mean_velocity": agg_vel,
    }

    print("-" * 78)
    print(" REPRODUCED VALIDATION SUMMARY:")
    print(f"   Torso Pitch Variance: {agg_pitch_var:.6f} rad² (Limit <= 0.025 rad² -> {'PASS' if agg_pitch_var <= 0.025 else 'DEFICIT'})")
    print(f"   Torso Roll Variance:  {agg_roll_var:.6f} rad² (Limit <= 0.015 rad² -> {'PASS' if agg_roll_var <= 0.015 else 'DEFICIT'})")
    print(f"   Fall Rate:            {agg_fall:.4f} (Limit <= 0.050 -> {'PASS' if agg_fall <= 0.050 else 'DEFICIT'})")
    print(f"   Foot Slip Distance:   {agg_slip:.5f} m/m")
    print(f"   Cost of Transport:    {agg_cot:.4f}")
    print(f"   Mean Forward Speed:   {agg_vel:.4f} m/s")
    print(f"   Traversal Success:    {agg_succ:.4f}")

    suite_desc = "30-EPISODE ENSEMBLE (answer.json)" if len(validation_seeds) >= 5 else f"{total_episodes}-EPISODE SUBSET (runs.jsonl)"
    print("\n" + "=" * 78)
    print(f" REPRODUCIBILITY VERIFICATION CHECK vs {suite_desc}")
    print("=" * 78)
    print(f" {'Metric Channel':<26} | {'Reported':<10} | {'Reproduced':<10} | {'Rel Diff':<9} | {'Tolerance':<9} | {'Status'}")
    print("-" * 78)

    all_passed = True
    metric_labels = [
        ("Torso Pitch Variance (rad²)", "m_torso_pitch_variance", ".6f"),
        ("Torso Roll Variance (rad²)", "m_torso_roll_variance", ".6f"),
        ("Ground Contact Slip (m/m)", "m_foot_slip_distance", ".5f"),
        ("Cost of Transport (CoT)", "m_cot", ".4f"),
        ("Fall Rate (ratio)", "m_fall_rate", ".4f"),
        ("Forward Velocity (m/s)", "m_mean_velocity", ".4f"),
    ]

    for label, key, fmt in metric_labels:
        rep_val = reported_benchmarks.get(key, 0.0)
        curr_val = reproduced_metrics[key]
        if abs(rep_val) > 1e-6:
            rel_diff = abs(curr_val - rep_val) / rep_val
        else:
            rel_diff = abs(curr_val - rep_val)

        passed = rel_diff <= 0.02
        if not passed:
            all_passed = False
        print(f" {label:<26} | {rep_val:<10{fmt}} | {curr_val:<10{fmt}} | {rel_diff*100:6.2f}%   | 2.00%     | {'PASS' if passed else 'FAIL'}")

    print("-" * 78)
    print(f" OVERALL VERIFICATION VERDICT: {'ALL METRICS REPRODUCED (PASS)' if all_passed else 'DEVIATION DETECTED'}")
    print("=" * 78)
    return reproduced_metrics


def main() -> None:
    parser = argparse.ArgumentParser(description="Deterministic reproduction and rerun for Quadruped Locomotion.")
    parser.add_argument("--seed", type=int, default=None, help="Run single seed (e.g. 201) instead of full 5-seed validation ensemble.")
    parser.add_argument("--render", action="store_true", help="Enable active offscreen visual rendering.")
    parser.add_argument("--record_video", action="store_true", help="Record and save rollout to artifacts/rerun_rollout.mp4.")
    args = parser.parse_args()

    seeds = [args.seed] if args.seed is not None else [201, 202, 203, 204, 205]
    run_verification(validation_seeds=seeds, render=args.render, record_video=args.record_video)


if __name__ == "__main__":
    main()
