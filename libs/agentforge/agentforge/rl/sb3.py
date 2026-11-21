"""Optional Stable-Baselines3 integration for Gymnasium environments."""
from __future__ import annotations

from dataclasses import dataclass
import importlib
import json
from pathlib import Path
from typing import Any, Callable, Sequence


ALGORITHMS = {"PPO", "A2C", "DQN", "SAC", "TD3", "DDPG"}


def _sb3_class(name: str):
    if name not in ALGORITHMS:
        raise ValueError(f"algorithm must be one of {sorted(ALGORITHMS)}")
    try:
        module = importlib.import_module("stable_baselines3")
    except ModuleNotFoundError as exc:
        raise RuntimeError("install the optional extra with `pip install -e '.[rl]'` to use SB3") from exc
    return getattr(module, name)


@dataclass
class SB3Policy:
    """Trained SB3 model with a small portable metadata file."""

    model: Any
    algorithm: str
    metadata: dict[str, Any]

    def predict(self, observation: Any, deterministic: bool = True) -> Any:
        action, _ = self.model.predict(observation, deterministic=deterministic)
        if hasattr(action, "tolist"):
            action = action.tolist()
        return action

    def save(self, directory: str | Path) -> Path:
        target = Path(directory).expanduser().resolve()
        target.mkdir(parents=True, exist_ok=True)
        self.model.save(str(target / "policy"))
        payload = {"schema_version": 1, "algorithm": self.algorithm, **self.metadata}
        (target / "policy.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        return target

    @classmethod
    def load(cls, directory: str | Path, *, env=None, device: str = "auto") -> "SB3Policy":
        target = Path(directory).expanduser().resolve()
        metadata = json.loads((target / "policy.json").read_text(encoding="utf-8"))
        if metadata.get("schema_version") != 1:
            raise ValueError("unsupported SB3 policy artifact version")
        algorithm = metadata["algorithm"]
        model_class = _sb3_class(algorithm)
        model = model_class.load(str(target / "policy"), env=env, device=device)
        return cls(model=model, algorithm=algorithm, metadata=metadata)


class SB3Trainer:
    """Train common single-agent RL algorithms without coupling the core API to SB3."""

    def __init__(self, algorithm: str = "PPO", *, policy: str | Any = "MlpPolicy", device: str = "auto") -> None:
        if algorithm not in ALGORITHMS:
            raise ValueError(f"algorithm must be one of {sorted(ALGORITHMS)}")
        self.algorithm, self.policy, self.device = algorithm, policy, device

    @classmethod
    def for_action_space(cls, kind: str, *, device: str = "auto") -> "SB3Trainer":
        """Choose a practical baseline algorithm for a discrete or continuous task."""
        choices = {"discrete": "PPO", "continuous": "PPO"}
        if kind not in choices:
            raise ValueError("kind must be 'discrete' or 'continuous'")
        return cls(choices[kind], device=device)

    def fit(
        self,
        environment: Any,
        *,
        total_timesteps: int,
        seed: int = 0,
        model_kwargs: dict[str, Any] | None = None,
        learn_kwargs: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> SB3Policy:
        """Train from an existing Gymnasium environment and return a policy."""
        if total_timesteps < 1:
            raise ValueError("total_timesteps must be positive")
        model_class = _sb3_class(self.algorithm)
        model = model_class(
            self.policy,
            environment,
            seed=seed,
            device=self.device,
            verbose=0,
            **(model_kwargs or {}),
        )
        model.learn(total_timesteps=total_timesteps, **(learn_kwargs or {}))
        info = {
            "seed": seed,
            "requested_timesteps": total_timesteps,
            "policy": self.policy if isinstance(self.policy, str) else repr(self.policy),
            **(metadata or {}),
        }
        return SB3Policy(model=model, algorithm=self.algorithm, metadata=info)


def evaluate_sb3(
    policy: SB3Policy,
    environment_factory: Callable[[], Any],
    *,
    seeds: Sequence[int],
) -> dict[str, Any]:
    """Evaluate using fresh environments and return per-episode evidence."""
    if not seeds:
        raise ValueError("evaluation needs at least one seed")
    episodes = []
    for seed in seeds:
        env = environment_factory()
        observation, _ = env.reset(seed=int(seed))
        total = 0.0
        success = False
        steps = 0
        while True:
            action = policy.predict(observation, deterministic=True)
            observation, reward, terminated, truncated, info = env.step(action)
            total += float(reward)
            steps += 1
            success = success or bool(info.get("success", False))
            if terminated or truncated:
                episodes.append({
                    "seed": int(seed), "return": total, "steps": steps,
                    "success": success, "terminated": bool(terminated), "truncated": bool(truncated),
                })
                break
        env.close()
    return {
        "episodes": episodes,
        "mean_return": sum(item["return"] for item in episodes) / len(episodes),
        "success_rate": sum(item["success"] for item in episodes) / len(episodes),
        "mean_steps": sum(item["steps"] for item in episodes) / len(episodes),
    }

