"""Demonstrate AutoMuJoCoEnv and interactive HTML5 visual replay generation."""
from pathlib import Path

from agentic_rl import AutoMuJoCoEnv, DomainRandomizationConfig, PPOPolicy, record_rollout_replay


def main():
    output = Path(__file__).resolve().parents[1] / "outputs"
    output.mkdir(parents=True, exist_ok=True)
    world_file = output / "cartpole.xml"

    if not world_file.is_file():
        raise FileNotFoundError(f"Missing {world_file}; run 04_mujoco_cartpole.py first to generate model.")

    print(f"Loading MuJoCo world via AutoMuJoCoEnv with domain randomization...")
    env = AutoMuJoCoEnv(
        world_file,
        action_repeat=2,
        max_episode_steps=250,
        domain_randomization=DomainRandomizationConfig(
            randomize_friction=True,
            randomize_damping=True,
        ),
    )

    print(f"  Auto-inferred observation dimension: {env.obs_dim}")
    print(f"  Auto-inferred action dimension:      {env.act_dim}")

    policy_file = output / "cartpole_ppo"
    if policy_file.is_file():
        print(f"Loading trained continuous PPO controller from {policy_file}...")
        policy = PPOPolicy.load(policy_file)
    else:
        # Fallback to simple proportional stabilization controller if not trained yet
        print("Using proportional controller...")
        policy = lambda obs: [-float(obs[1]) * 4.0 - float(obs[3]) * 0.5]

    replay_path = output / "cartpole_interactive_replay.html"
    print("Recording offscreen visual rollout and generating interactive HTML replay...")
    record_rollout_replay(
        env,
        policy,
        replay_path,
        max_steps=150,
        frame_stride=1,
        seed=101,
    )

    print(f"Replay successfully generated at:\n  {replay_path}")


if __name__ == "__main__":
    main()
