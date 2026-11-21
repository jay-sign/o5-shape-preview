"""High-level train/evaluate API for a single-agent RL task."""
from __future__ import annotations

from dataclasses import dataclass
import importlib.util
from typing import Any, Callable, Sequence

from .tabular import EvaluationSummary, QLearningPolicy, QLearningTrainer, evaluate


@dataclass(frozen=True)
class TrainingOutcome:
    policy: Any
    history: dict[str, Any]


class RLTask:
    """Train and evaluate a policy against fresh environments from a factory.

    The single-agent environment may implement the lightweight local contract.
    For SB3 it must expose ``gymnasium()`` or already be a Gymnasium Env.
    """

    def __init__(self, name: str, environment_factory: Callable[[], Any]) -> None:
        if not name:
            raise ValueError("task name must not be empty")
        self.name = name
        self.environment_factory = environment_factory

    def train(
        self,
        *,
        algorithm: str = "q_learning",
        seed: int = 0,
        episodes: int = 2000,
        total_timesteps: int = 100_000,
        trainer_config: dict[str, Any] | None = None,
        progress_callback: Callable[[dict[str, Any]], None] | None = None,
        progress_interval: int = 250,
    ) -> TrainingOutcome:
        """Train a tabular policy or optional SB3 model using this task's env factory."""
        config = dict(trainer_config or {})
        if algorithm.lower() in {"q_learning", "q-learning", "tabular_q_learning"}:
            trainer = QLearningTrainer(**config)
            policy, history = trainer.fit(
                self.environment_factory,
                episodes=episodes,
                seed=seed,
                progress_callback=progress_callback,
                progress_interval=progress_interval,
            )
            history["task"] = self.name
            return TrainingOutcome(policy=policy, history=history)

        if algorithm.lower() in {"ppo", "proximal_policy_optimization"}:
            from .ppo import PPOTrainer
            trainer = PPOTrainer(**config)
            policy, history = trainer.fit(
                self.environment_factory,
                total_timesteps=total_timesteps,
                seed=seed,
                progress_callback=progress_callback,
                progress_interval=progress_interval,
            )
            history["task"] = self.name
            return TrainingOutcome(policy=policy, history=history)

        if algorithm.lower() in {"sac", "soft_actor_critic"}:
            from .sac import SACTrainer
            trainer = SACTrainer(**config)
            policy, history = trainer.fit(
                self.environment_factory,
                total_timesteps=total_timesteps,
                seed=seed,
                progress_callback=progress_callback,
                progress_interval=progress_interval,
            )
            history["task"] = self.name
            return TrainingOutcome(policy=policy, history=history)

        if progress_callback is not None:
            raise ValueError("progress_callback is currently supported only by tabular Q-learning")
        if not importlib.util.find_spec("stable_baselines3"):
            raise RuntimeError("install the optional extra with `pip install -e '.[rl]'` to use SB3 algorithms")
        from .sb3 import SB3Trainer

        trainer = SB3Trainer(
            algorithm.upper(),
            policy=config.pop("policy", "MlpPolicy"),
            device=config.pop("device", "auto"),
        )
        environment = _gymnasium_environment(self.environment_factory())
        try:
            policy = trainer.fit(
                environment,
                total_timesteps=total_timesteps,
                seed=seed,
                model_kwargs=config.pop("model_kwargs", None),
                learn_kwargs=config.pop("learn_kwargs", None),
                metadata={"task": self.name, "trainer_config": config},
            )
        finally:
            close = getattr(environment, "close", None)
            if callable(close):
                close()
        return TrainingOutcome(policy=policy, history={
            "task": self.name,
            "algorithm": trainer.algorithm,
            "seed": seed,
            "requested_timesteps": total_timesteps,
        })

    def evaluate(self, policy: Any, *, seeds: Sequence[int]) -> Any:
        """Evaluate a trained policy on independent seeds using fresh environments."""
        from .sb3 import SB3Policy, evaluate_sb3

        if isinstance(policy, SB3Policy):
            return evaluate_sb3(
                policy,
                lambda: _gymnasium_environment(self.environment_factory()),
                seeds=seeds,
            )
        if not isinstance(policy, QLearningPolicy) and not callable(policy) and not hasattr(policy, "predict"):
            raise TypeError("policy must be callable or expose predict(observation)")
        return evaluate(policy, self.environment_factory, seeds=seeds)


def _gymnasium_environment(environment: Any) -> Any:
    adapter = getattr(environment, "gymnasium", None)
    return adapter() if callable(adapter) else environment

