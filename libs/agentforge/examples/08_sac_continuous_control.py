"""Sample-efficient continuous control using native PyTorch Soft Actor-Critic (SAC)."""
from pathlib import Path

from agentforge import PointNavigation, RLTask


def main():
    output = Path(__file__).resolve().parents[1] / "outputs"
    output.mkdir(parents=True, exist_ok=True)

    task = RLTask("point_navigation_sac", lambda: PointNavigation())

    print("Training SAC with automatic entropy temperature tuning...")
    trained = task.train(
        algorithm="SAC",
        total_timesteps=4000,
        seed=101,
        trainer_config={
            "start_steps": 200,
            "update_after": 200,
            "batch_size": 64,
            "buffer_size": 50_000,
            "device": "cpu",
        },
    )

    evaluation = task.evaluate(trained.policy, seeds=[201, 202, 203, 204])
    artifact = trained.policy.save(output / "point_navigation_sac")

    print("SAC Training History:", trained.history)
    print("SAC Evaluation:", evaluation)
    print("Saved SAC Policy Artifact:", artifact)


if __name__ == "__main__":
    main()
