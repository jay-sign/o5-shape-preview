"""Train and evaluate a Q-learning policy with no external RL dependencies."""
from pathlib import Path
import json

from agentforge import GridNavigation, RLTask, RandomPolicy
from agentforge.rl.tabular import evaluate


def make_maze():
    return GridNavigation(
        size=7,
        start=(0, 0),
        goal=(6, 6),
        walls={(0, 2), (1, 2), (2, 2), (3, 2), (4, 4), (5, 4)},
        max_steps=100,
    )


def main():
    task = RLTask("seven_by_seven_maze", make_maze)
    trained = task.train(algorithm="q_learning", episodes=1800, seed=23)
    evaluation = task.evaluate(trained.policy, seeds=[201, 202, 203, 204, 205, 206, 207, 208, 209, 210])
    random_baseline = evaluate(RandomPolicy(range(4), seed=91), make_maze, seeds=[201, 202, 203, 204, 205, 206, 207, 208, 209, 210])
    out = Path(__file__).resolve().parents[1] / "outputs"
    out.mkdir(parents=True, exist_ok=True)
    policy_file = trained.policy.save(out / "maze_q_policy.json")
    evaluation_file = out / "maze_evaluation.json"
    evaluation_file.write_text(json.dumps({
        "schema_version": 1,
        "task": "seven_by_seven_maze",
        "maze": {"size": 7, "start": [0, 0], "goal": [6, 6], "walls": [[0, 2], [1, 2], [2, 2], [3, 2], [4, 4], [5, 4]]},
        "training": {key: value for key, value in trained.history.items() if key != "returns"},
        "training_returns": trained.history["returns"],
        "learned_policy": evaluation.summary,
        "learned_episodes": list(evaluation.episodes),
        "random_baseline": random_baseline.summary,
        "random_episodes": list(random_baseline.episodes),
    }, indent=2) + "\n", encoding="utf-8")
    print("Training:", {k: v for k, v in trained.history.items() if k != "returns"})
    print("Learned policy:", evaluation.summary)
    print("Random baseline:", random_baseline.summary)
    print("Policy artifact:", policy_file)
    print("Evaluation artifact:", evaluation_file)


if __name__ == "__main__":
    main()

