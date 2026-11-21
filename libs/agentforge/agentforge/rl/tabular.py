"""A compact tabular Q-learning backend with reproducible evaluation."""
from __future__ import annotations

from dataclasses import dataclass
import json
import math
import random
from pathlib import Path
from typing import Any, Callable, Sequence

from ..core import SingleAgentEnvironment

EnvironmentFactory = Callable[[], SingleAgentEnvironment]


@dataclass(frozen=True)
class EvaluationSummary:
    episodes: tuple[dict[str, Any], ...]

    @property
    def mean_return(self) -> float:
        return sum(float(episode["return"]) for episode in self.episodes) / max(1, len(self.episodes))

    @property
    def success_rate(self) -> float:
        if not self.episodes:
            return 0.0
        return sum(bool(episode["success"]) for episode in self.episodes) / len(self.episodes)

    @property
    def mean_steps(self) -> float:
        return sum(int(episode["steps"]) for episode in self.episodes) / max(1, len(self.episodes))

    @property
    def summary(self) -> dict[str, Any]:
        return {
            "episodes": len(self.episodes),
            "mean_return": self.mean_return,
            "success_rate": self.success_rate,
            "mean_steps": self.mean_steps,
        }


class QLearningPolicy:
    """Greedy policy loaded from a tabular Q-learning run."""

    def __init__(self, q_values: Sequence[Sequence[float]], *, seed: int = 0) -> None:
        self.q_values = tuple(tuple(float(value) for value in row) for row in q_values)
        if not self.q_values or not self.q_values[0]:
            raise ValueError("q_values must be a non-empty table")
        if any(len(row) != len(self.q_values[0]) for row in self.q_values):
            raise ValueError("every state must have the same action count")
        self._rng = random.Random(seed)

    def predict(self, observation: int, deterministic: bool = True) -> int:
        state = int(observation)
        if not 0 <= state < len(self.q_values):
            raise ValueError(f"observation {observation!r} is outside the saved state range")
        values = self.q_values[state]
        best = max(values)
        choices = [index for index, value in enumerate(values) if value == best]
        if deterministic or len(choices) == 1:
            return choices[0]
        return self._rng.choice(choices)

    def decide(self, observation, context):
        from ..core import Decision
        return Decision(action=self.predict(observation), details={"policy": "tabular_q_learning"})

    def save(self, path: str | Path) -> Path:
        target = Path(path).expanduser().resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({"schema_version": 1, "q_values": self.q_values}, indent=2) + "\n", encoding="utf-8")
        return target

    @classmethod
    def load(cls, path: str | Path, *, seed: int = 0) -> "QLearningPolicy":
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        if payload.get("schema_version") != 1:
            raise ValueError("unsupported Q-learning policy file version")
        return cls(payload["q_values"], seed=seed)


class QLearningTrainer:
    """Train a discrete tabular policy.

    This is a useful built-in baseline for small finite state spaces. For
    continuous observations, image inputs, or large spaces, use ``SB3Trainer``.
    """

    def __init__(
        self,
        *,
        alpha: float = 0.2,
        gamma: float = 0.98,
        epsilon: float = 1.0,
        epsilon_min: float = 0.03,
        epsilon_decay: float = 0.995,
    ) -> None:
        if not 0 < alpha <= 1 or not 0 <= gamma <= 1:
            raise ValueError("alpha must be in (0, 1] and gamma must be in [0, 1]")
        if not 0 <= epsilon_min <= epsilon <= 1 or not 0 < epsilon_decay <= 1:
            raise ValueError("epsilon values must satisfy 0 <= epsilon_min <= epsilon <= 1 and 0 < decay <= 1")
        self.alpha, self.gamma = alpha, gamma
        self.epsilon, self.epsilon_min, self.epsilon_decay = epsilon, epsilon_min, epsilon_decay

    def fit(
        self,
        environment_factory: EnvironmentFactory,
        *,
        episodes: int = 2000,
        seed: int = 0,
        progress_callback: Callable[[dict[str, Any]], None] | None = None,
        progress_interval: int = 250,
    ) -> tuple[QLearningPolicy, dict[str, Any]]:
        """Train and return the policy plus a compact training history."""
        if episodes < 1:
            raise ValueError("episodes must be positive")
        if progress_interval < 1:
            raise ValueError("progress_interval must be positive")
        probe = environment_factory()
        try:
            n_states = getattr(probe, "n_states", None)
            n_actions = getattr(probe, "n_actions", None)
            if not isinstance(n_states, int) or not isinstance(n_actions, int) or n_states < 1 or n_actions < 1:
                raise TypeError("tabular environments must expose positive integer n_states and n_actions")
        finally:
            probe.close()
        q = [[0.0] * n_actions for _ in range(n_states)]
        rng = random.Random(seed)
        epsilon = self.epsilon
        returns: list[float] = []
        lengths: list[int] = []
        for episode in range(episodes):
            env = environment_factory()
            try:
                state, _ = env.reset(seed=seed + episode)
                total = 0.0
                ended = False
                for step in range(getattr(env, "max_steps", 1000)):
                    state_index = int(state)
                    if not 0 <= state_index < n_states:
                        raise ValueError(f"observation {state!r} is outside the tabular state range")
                    action = rng.randrange(n_actions) if rng.random() < epsilon else _argmax(q[state_index], rng)
                    transition = env.step(action)
                    next_state = int(transition.observation)
                    if not 0 <= next_state < n_states:
                        raise ValueError(f"observation {transition.observation!r} is outside the tabular state range")
                    reward = float(transition.reward)
                    if not math.isfinite(reward):
                        raise ValueError("environment returned a non-finite reward")
                    bootstrap = 0.0 if transition.terminated else max(q[next_state])
                    target = reward + self.gamma * bootstrap
                    q[state_index][action] += self.alpha * (target - q[state_index][action])
                    total += reward
                    state = transition.observation
                    if transition.terminated or transition.truncated:
                        lengths.append(step + 1)
                        ended = True
                        break
                if not ended:
                    raise RuntimeError("environment did not terminate or truncate within max_steps")
            finally:
                env.close()
            returns.append(total)
            epsilon = max(self.epsilon_min, epsilon * self.epsilon_decay)
            episode_number = episode + 1
            if progress_callback and (episode_number % progress_interval == 0 or episode_number == episodes):
                window = returns[-100:]
                progress_callback({
                    "episode": episode_number,
                    "episodes": episodes,
                    "epsilon": epsilon,
                    "episode_return": total,
                    "mean_return_last_100": sum(window) / len(window),
                    "policy": QLearningPolicy(q, seed=seed),
                })
        probe.close()
        policy = QLearningPolicy(q, seed=seed)
        history = {
            "algorithm": "tabular_q_learning",
            "seed": seed,
            "episodes": episodes,
            "alpha": self.alpha,
            "gamma": self.gamma,
            "epsilon_start": self.epsilon,
            "epsilon_final": epsilon,
            "mean_return_last_100": sum(returns[-100:]) / min(100, len(returns)),
            "mean_episode_length_last_100": sum(lengths[-100:]) / max(1, min(100, len(lengths))),
            "returns": returns,
        }
        return policy, history


def _argmax(values: Sequence[float], rng: random.Random) -> int:
    best = max(values)
    return rng.choice([index for index, value in enumerate(values) if value == best])


def evaluate(
    policy: Any,
    environment_factory: EnvironmentFactory,
    *,
    seeds: Sequence[int],
) -> EvaluationSummary:
    """Evaluate a policy on independent, explicitly supplied episode seeds."""
    if not seeds:
        raise ValueError("evaluation needs at least one seed")
    episodes: list[dict[str, Any]] = []
    for seed in seeds:
        env = environment_factory()
        try:
            observation, _ = env.reset(seed=int(seed))
            total = 0.0
            success = False
            ended = False
            for step in range(getattr(env, "max_steps", 1000)):
                if hasattr(policy, "predict"):
                    try:
                        action = policy.predict(observation, deterministic=True)
                    except TypeError:
                        action = policy.predict(observation)
                else:
                    action = policy(observation)
                transition = env.step(action)
                reward = float(transition.reward)
                if not math.isfinite(reward):
                    raise ValueError("environment returned a non-finite reward")
                observation = transition.observation
                total += reward
                success = success or bool(transition.info.get("success", False))
                if transition.terminated or transition.truncated:
                    episodes.append({
                        "seed": int(seed),
                        "return": total,
                        "steps": step + 1,
                        "success": success,
                        "terminated": transition.terminated,
                        "truncated": transition.truncated,
                    })
                    ended = True
                    break
            if not ended:
                raise RuntimeError("environment did not terminate or truncate within max_steps")
        finally:
            env.close()
    return EvaluationSummary(tuple(episodes))

