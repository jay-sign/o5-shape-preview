"""Train continuous navigation policy using high-throughput vectorized environments."""
from pathlib import Path

from agentic_rl import PointNavigation, RLTask, make_vec


def main():
    output = Path(__file__).resolve().parents[1] / "outputs"
    output.mkdir(parents=True, exist_ok=True)

    # 1. Vectorized environment factory with 4 parallel instances
    def env_factory():
        return PointNavigation()

    vec = make_vec(env_factory, n_envs=4)
    obs, infos = vec.reset(seed=42)
    print(f"Vectorized environment initialized: {vec.num_envs} instances, batched obs shape: {obs.shape}")
    vec.close()

    # 2. Train continuous PPO on PointNavigation
    task = RLTask("point_navigation_ppo", env_factory)
    trained = task.train(
        algorithm="PPO",
        total_timesteps=8000,
        seed=42,
        trainer_config={"n_steps": 512, "batch_size": 64},
    )

    evaluation = task.evaluate(trained.policy, seeds=[101, 102, 103, 104])
    artifact = trained.policy.save(output / "point_navigation_ppo")

    print("Training History:", trained.history)
    print("Evaluation Summary:", evaluation)
    print("Policy saved to:", artifact)


if __name__ == "__main__":
    main()
