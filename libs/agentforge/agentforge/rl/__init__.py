"""Reinforcement-learning trainers and evaluation helpers."""
from __future__ import annotations

import importlib

from .tabular import EvaluationSummary, QLearningPolicy, QLearningTrainer, evaluate
from .task import RLTask, TrainingOutcome
from .vec_env import AsyncVectorEnv, SyncVectorEnv, VectorEnv, make_vec

_TORCH_EXPORTS = {
    "ActorCritic": ".ppo",
    "PPOPolicy": ".ppo",
    "PPOTrainer": ".ppo",
    "ReplayBuffer": ".sac",
    "SACPolicy": ".sac",
    "SACTrainer": ".sac",
    "SquashedGaussianActor": ".sac",
    "TwinQCritic": ".sac",
}


def __getattr__(name: str):
    mod_rel = _TORCH_EXPORTS.get(name)
    if mod_rel is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    try:
        mod = importlib.import_module(mod_rel, __name__)
    except ImportError as exc:
        if "torch" in str(exc):
            raise ImportError(
                f"{name} requires PyTorch ('torch'), which is not installed in this environment. "
                "Use QLearningTrainer ('q_learning') or evolutionary search instead."
            ) from exc
        raise
    val = getattr(mod, name)
    globals()[name] = val
    return val


__all__ = [
    "ActorCritic",
    "AsyncVectorEnv",
    "EvaluationSummary",
    "PPOPolicy",
    "PPOTrainer",
    "QLearningPolicy",
    "QLearningTrainer",
    "RLTask",
    "ReplayBuffer",
    "SACPolicy",
    "SACTrainer",
    "SquashedGaussianActor",
    "SyncVectorEnv",
    "TrainingOutcome",
    "TwinQCritic",
    "VectorEnv",
    "evaluate",
    "make_vec",
]
