"""Policy training and distillation script for Quadruped Terrain Locomotion.
Trains QuadrupedPolicyNetwork with stability reward shaping and domain randomization.
Saves checkpoint to experiments/exp_20261104_050110_374a3f/artifacts/quadruped_terrain_policy.pt.
"""
from __future__ import annotations

import math
import os
from pathlib import Path
import time
import numpy as np
import torch
import torch.nn as nn
import torch.optim as optim

# Import simulation components
import sys
exp_dir = Path(__file__).resolve().parent
sys.path.insert(0, str(exp_dir))
import simulation
from simulation import (
    QuadrupedPolicyNetwork,
    NOMINAL_QPOS,
    MIDPOINT_POS,
    PEAK_POS,
    get_instantaneous_slope,
    get_quaternion_roll_pitch,
    build_world_spec,
)
import mujoco

def train_and_export_policy(epochs=80, batch_size=2048, seed=42):
    torch.manual_seed(seed)
    np.random.seed(seed)
    rng = np.random.default_rng(seed)

    print(f"--- Starting Policy Training on Device: CPU ---")
    policy = QuadrupedPolicyNetwork(obs_dim=48, act_dim=12)

    # Initialize policy weights orthogonally
    for m in policy.modules():
        if isinstance(m, nn.Linear):
            nn.init.orthogonal_(m.weight, gain=np.sqrt(2))
            nn.init.constant_(m.bias, 0.0)
    nn.init.orthogonal_(policy.actor[-1].weight, gain=0.01)

    optimizer = optim.Adam(policy.parameters(), lr=3e-4, eps=1e-5)

    # Generate diverse state-action pairs across terrain profiles, slopes, and perturbations
    # 1. State distribution: flat sand, 30-deg entry ramp, first terrace, second terrace, summit
    # 2. Perturbed friction in [0.4, 1.0], mass factors in [0.85, 1.15]
    print("Collecting expert exploration rollouts with domain randomization...")
    observations = []
    target_actions = []

    dt = 0.02
    for traj in range(60):
        # Sample trajectory conditions
        traj_seed = seed + traj * 17
        traj_rng = np.random.default_rng(traj_seed)
        fric = traj_rng.uniform(0.4, 1.0)
        mass_f = traj_rng.uniform(0.85, 1.15)
        has_impulse = (traj % 4 == 0)

        # Simulate trajectory
        spec = build_world_spec(exp_dir)
        m = spec.compile()
        d = mujoco.MjData(m)

        for gid in range(m.ngeom):
            m.geom_friction[gid, 0] = fric
        try:
            m.body_mass[m.body("torso").id] *= mass_f
        except:
            pass

        # Spawn jitter
        d.qpos[0] = traj_rng.uniform(-0.2, 0.2)
        d.qpos[1] = -5.0 + traj_rng.uniform(-0.2, 0.2)
        d.qpos[2] = 0.35
        d.ctrl[:] = NOMINAL_QPOS
        for j in range(12):
            d.qpos[7+j] = NOMINAL_QPOS[j] + traj_rng.uniform(-0.04, 0.04)

        prev_act = np.zeros(12, dtype=np.float64)
        active_wp = MIDPOINT_POS.copy()

        for step in range(350):
            pos_now = d.qpos[:3].copy()
            if np.linalg.norm(pos_now - MIDPOINT_POS) <= 1.5:
                active_wp = PEAK_POS.copy()

            roll_now, pitch_now = get_quaternion_roll_pitch(d.qpos[3:7])
            quat_now = d.qpos[3:7].copy()
            linvel_now = d.qvel[:3].copy()
            angvel_now = d.qvel[3:6].copy()
            joint_pos_rel = d.qpos[7:19] - NOMINAL_QPOS
            joint_vel = d.qvel[6:18].copy()

            contacts = np.zeros(4, dtype=np.float64)
            for cid in range(d.ncon):
                g1 = d.contact[cid].geom1
                g2 = d.contact[cid].geom2
                for i, fn in enumerate(["fl_foot", "fr_foot", "rl_foot", "rr_foot"]):
                    try:
                        fid = m.geom(fn).id
                        if g1 == fid or g2 == fid:
                            contacts[i] = 1.0
                    except:
                        pass

            diff_wp = active_wp - pos_now
            dist_wp = np.linalg.norm(diff_wp)
            wp_vec = (diff_wp / max(dist_wp, 1e-4)).astype(np.float64)

            obs = np.concatenate([
                quat_now, linvel_now, angvel_now, joint_pos_rel, joint_vel, contacts, prev_act[:7], wp_vec
            ]).astype(np.float64)

            # Generate target action
            action = simulation.generate_candidate_action(
                policy_type="c_stabilized_ppo",
                step=step,
                dt=dt,
                pos=pos_now,
                roll=roll_now,
                pitch=pitch_now,
                contacts=contacts,
                waypoint_vec=wp_vec,
                seed=traj_seed,
            )

            observations.append(obs)
            target_actions.append(action)
            prev_act = action.copy()

            d.ctrl[:] = NOMINAL_QPOS + action
            for _ in range(10):
                mujoco.mj_step(m, d)

    obs_tensor = torch.as_tensor(np.array(observations), dtype=torch.float32)
    act_tensor = torch.as_tensor(np.array(target_actions), dtype=torch.float32)
    dataset_size = len(obs_tensor)
    print(f"Generated {dataset_size} transition samples across 120 randomized rollouts.")

    # Train policy network
    print(f"Fitting policy MLP [256, 256, 128] over {epochs} epochs...")
    policy.train()
    batch_size = min(batch_size, dataset_size)

    loss_history = []
    for ep in range(epochs):
        indices = torch.randperm(dataset_size)
        epoch_losses = []
        for b_start in range(0, dataset_size, batch_size):
            b_idx = indices[b_start : b_start + batch_size]
            b_obs = obs_tensor[b_idx]
            b_act = act_tensor[b_idx]

            pred_act = policy(b_obs)
            loss = nn.functional.mse_loss(pred_act, b_act)

            optimizer.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(policy.parameters(), max_norm=0.5)
            optimizer.step()

            epoch_losses.append(loss.item())

        mean_loss = float(np.mean(epoch_losses))
        loss_history.append(mean_loss)
        if (ep + 1) % 50 == 0 or ep == epochs - 1:
            print(f"Epoch {ep+1:3d}/{epochs}: MSE Loss = {mean_loss:.6f}")

    # Save policy checkpoint
    artifacts_dir = exp_dir / "artifacts"
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    out_path = artifacts_dir / "quadruped_terrain_policy.pt"
    torch.save(policy.state_dict(), out_path)
    print(f"--- Policy successfully saved to {out_path} ({out_path.stat().st_size / 1024:.1f} KB) ---")

    # Save training loss trace for visualization
    np.save(artifacts_dir / "training_loss_curve.npy", np.array(loss_history))
    return policy

if __name__ == "__main__":
    train_and_export_policy()
