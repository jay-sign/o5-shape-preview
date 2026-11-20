"""Train and record an inspectable biped policy on uneven terrain."""
from __future__ import annotations

import json
from pathlib import Path

from agentic_rl import BipedTerrain, RLTask, RandomPolicy
from agentic_rl.rl.tabular import evaluate


def make_environment():
    return BipedTerrain(course_tiles=36, max_steps=90)


def record_rollout(policy, seed: int):
    environment = make_environment()
    state, reset_info = environment.reset(seed=seed)
    frames = [{"tick": 0, **{key: reset_info[key] for key in (
        "x", "ground_height", "tilt", "stability", "terrain_type", "terrain_index", "gait_phase", "action_name", "event",
    )}, "reward": 0.0}]
    total_return = 0.0
    status = "time_limit"
    try:
        for _ in range(environment.max_steps):
            action = policy.predict(state, deterministic=True)
            transition = environment.step(action)
            total_return += float(transition.reward)
            state = transition.observation
            frames.append({"tick": len(frames), **transition.info, "reward": float(transition.reward), "action": int(action)})
            if transition.terminated or transition.truncated:
                status = "completed" if transition.info.get("success") else "fallen" if transition.terminated else "truncated"
                break
    finally:
        environment.close()
    return {"seed": seed, "status": status, "return": total_return, "course": reset_info["course"], "frames": frames}


def main():
    task = RLTask("planar_biped_rough_terrain", make_environment)
    trained = task.train(
        algorithm="q_learning",
        episodes=6000,
        seed=311,
        trainer_config={"alpha": 0.18, "gamma": 0.985, "epsilon_decay": 0.997, "epsilon_min": 0.025},
    )
    seeds = list(range(8101, 8141))
    learned = task.evaluate(trained.policy, seeds=seeds)
    random_baseline = evaluate(RandomPolicy(range(BipedTerrain.n_actions), seed=41), make_environment, seeds=seeds)
    rollout = record_rollout(trained.policy, seed=8101)

    root = Path(__file__).resolve().parents[1]
    output = root / "outputs"
    output.mkdir(parents=True, exist_ok=True)
    trained.policy.save(output / "biped_q_policy.json")
    payload = {
        "schema_version": 1,
        "task": "planar_biped_rough_terrain",
        "action_names": ["cautious", "walk", "high_step", "leap", "brace"],
        "training": {key: value for key, value in trained.history.items() if key != "returns"},
        "training_returns": trained.history["returns"],
        "evaluation": learned.summary,
        "evaluation_episodes": list(learned.episodes),
        "random_baseline": random_baseline.summary,
        "random_episodes": list(random_baseline.episodes),
        "rollout": rollout,
        "model_note": "Planar locomotion proxy with discrete balance and terrain classes; not a rigid-body physics model.",
    }
    evidence = output / "biped_terrain_run.json"
    evidence.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print("Training:", {key: value for key, value in trained.history.items() if key != "returns"})
    print("Learned policy:", learned.summary)
    print("Random baseline:", random_baseline.summary)
    print("Showcase rollout:", {key: rollout[key] for key in ("seed", "status", "return")})
    print("Evidence:", evidence)


if __name__ == "__main__":
    main()
