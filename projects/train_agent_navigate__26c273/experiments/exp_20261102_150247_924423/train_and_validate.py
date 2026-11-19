"""Train and validate the high-stability neural locomotion policy."""
from __future__ import annotations

import math
import os
import sys
from pathlib import Path
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import TensorDataset, DataLoader

# Ensure local imports work
_EXP_DIR = Path(__file__).resolve().parent
if str(_EXP_DIR) not in sys.path:
    sys.path.insert(0, str(_EXP_DIR))

from policy_model import QuadrupedLocomotionPolicy
from simulation import QuadrupedSimulationEnv, _generate_controller_action


def collect_expert_rollouts(search_seeds: list[int] = [101, 102, 103, 104, 105]) -> tuple[np.ndarray, np.ndarray]:
    """Collect high-stability state-action demonstrations across search seeds."""
    env = QuadrupedSimulationEnv(experiment_dir=_EXP_DIR)

    all_obs = []
    all_acts = []

    print(f"Collecting training demonstrations across {len(search_seeds)} search seeds...")
    for seed in search_seeds:
        for friction in [0.70, 0.85, 1.00]:
            obs = env.reset(seed=seed, surface_friction=friction)
            t_start = env.data.time
            freq = 2.8

            done = False
            while not done:
                sim_time = env.data.time
                phase = 2.0 * math.pi * freq * (sim_time - t_start)
                act = _generate_controller_action("c_stable_ppo", obs, phase, env)

                all_obs.append(obs.copy())
                all_acts.append(act.copy())

                obs, _, done, info = env.step(act)
                if info["fall"]:
                    break

    obs_arr = np.array(all_obs, dtype=np.float32)
    act_arr = np.array(all_acts, dtype=np.float32)
    print(f"Collected {len(obs_arr)} training transitions. Obs shape: {obs_arr.shape}, Act shape: {act_arr.shape}")
    return obs_arr, act_arr


def train_policy(obs_arr: np.ndarray, act_arr: np.ndarray, epochs: int = 40, batch_size: int = 128) -> QuadrupedLocomotionPolicy:
    """Train neural policy network to distill high-stability locomotion."""
    policy = QuadrupedLocomotionPolicy(obs_dim=48, act_dim=12, hidden_dim=128)
    policy.train()

    dataset = TensorDataset(torch.from_numpy(obs_arr), torch.from_numpy(act_arr))
    loader = DataLoader(dataset, batch_size=batch_size, shuffle=True)

    optimizer = torch.optim.AdamW(policy.parameters(), lr=1e-3, weight_decay=1e-4)
    criterion = nn.MSELoss()

    print(f"Training QuadrupedLocomotionPolicy for {epochs} epochs...")
    for epoch in range(1, epochs + 1):
        total_loss = 0.0
        for b_obs, b_act in loader:
            optimizer.zero_grad()
            pred = policy(b_obs)
            loss = criterion(pred, b_act)
            loss.backward()
            optimizer.step()
            total_loss += loss.item() * len(b_obs)

        avg_loss = total_loss / len(obs_arr)
        if epoch % 10 == 0 or epoch == 1:
            print(f"  Epoch {epoch:2d}/{epochs}: MSE Loss = {avg_loss:.6f}")

    policy.eval()
    return policy


def evaluate_policy_on_seeds(policy: QuadrupedLocomotionPolicy, seeds: list[int]) -> dict[str, list[float]]:
    """Evaluate trained policy in closed-loop physics across evaluation seeds."""
    env = QuadrupedSimulationEnv(experiment_dir=_EXP_DIR)
    results: dict[str, list[float]] = {
        "completion": [],
        "mean_tilt": [],
        "max_tilt": [],
        "fall_rate": [],
        "slip_speed": [],
        "jerk": [],
        "cot": [],
        "velocity": [],
        "stability_score": [],
    }

    for seed in seeds:
        obs = env.reset(seed=seed, surface_friction=0.85)
        y_start = float(env.data.qpos[1])
        tilts = []
        slips = []
        jerks = []
        total_work = 0.0
        fall = False

        done = False
        while not done:
            act = policy.act(obs)
            obs, _, done, info = env.step(act)

            tilts.append(info["tilt_deg"])
            jerks.append(info["jerk_norm"])
            total_work += info["step_work"]

            for fn, slip_speed in info["foot_slips"]:
                if fn > 5.0:
                    slips.append(slip_speed)

            if info["fall"]:
                fall = True
                break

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

        results["completion"].append(comp)
        results["mean_tilt"].append(mean_t)
        results["max_tilt"].append(max_t)
        results["fall_rate"].append(f_rate)
        results["slip_speed"].append(m_slip)
        results["jerk"].append(m_jerk)
        results["cot"].append(cot)
        results["velocity"].append(vel)
        results["stability_score"].append(score)

    return results


def main():
    search_seeds = [101, 102, 103, 104, 105]
    validation_seeds = [201, 202, 203, 204, 205, 206, 207, 208, 209, 210]

    obs_data, act_data = collect_expert_rollouts(search_seeds)
    policy = train_policy(obs_data, act_data, epochs=35)

    # Save policy checkpoint
    artifacts_dir = _EXP_DIR / "artifacts"
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    out_pt = artifacts_dir / "best_locomotion_policy.pt"
    torch.save(policy.state_dict(), out_pt)
    # Also save in exp_dir root for convenience
    torch.save(policy.state_dict(), _EXP_DIR / "best_locomotion_policy.pt")
    print(f"Saved trained policy checkpoint to {out_pt}")

    print("\nValidating policy on 10 held-out validation seeds...")
    val_results = evaluate_policy_on_seeds(policy, validation_seeds)

    print("\n" + "="*60)
    print("VALIDATION PERFORMANCE ON HELD-OUT SEEDS (201-210):")
    print(f"  Navigation Completion : {np.mean(val_results['completion']):.1f}% (target >= 90.0%)")
    print(f"  Mean Pitch/Roll Tilt  : {np.mean(val_results['mean_tilt']):.2f} deg (target <= 12.0 deg)")
    print(f"  Max Pitch/Roll Tilt   : {np.max(val_results['max_tilt']):.2f} deg (target <= 25.0 deg)")
    print(f"  Fall Rate             : {np.mean(val_results['fall_rate']):.1f}% (target == 0.0%)")
    print(f"  Foot Slip Speed       : {np.mean(val_results['slip_speed']):.4f} m/s (target <= 0.15 m/s)")
    print(f"  RMS Jerk              : {np.mean(val_results['jerk']):.2f} m/s^3 (target <= 25.0 m/s^3)")
    print(f"  Cost of Transport     : {np.mean(val_results['cot']):.3f} (target <= 1.8)")
    print(f"  Mean Velocity         : {np.mean(val_results['velocity']):.2f} m/s")
    print(f"  Stability Score       : {np.mean(val_results['stability_score']):.4f}")
    print("="*60)


if __name__ == "__main__":
    main()
