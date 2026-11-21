"""Optional PPO continuous-control example; install the rl extra first."""
from pathlib import Path

from agentforge import PointNavigation, RLTask
from agentforge.rl.sb3 import SB3Policy


def make_navigation():
    return PointNavigation(max_steps=160)


def main():
    task = RLTask("continuous_point_navigation", make_navigation)
    trained = task.train(
        algorithm="PPO",
        total_timesteps=60_000,
        seed=31,
        trainer_config={"policy": "MlpPolicy", "device": "cpu"},
    )
    evaluation = task.evaluate(trained.policy, seeds=[301, 302, 303, 304, 305, 306, 307, 308, 309, 310])
    artifact = trained.policy.save(Path(__file__).resolve().parents[1] / "outputs" / "point_navigation_ppo")
    print("Training:", trained.history)
    print("Held-out evaluation:", evaluation)
    print("Policy artifact:", artifact)


if __name__ == "__main__":
    main()

