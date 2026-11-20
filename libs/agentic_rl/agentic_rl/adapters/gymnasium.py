"""Lazy adapter from the local single-agent contract to Gymnasium."""
from __future__ import annotations

from typing import Any, Callable


def to_gymnasium(
    environment_factory: Callable[[], Any],
    *,
    observation_space: Any,
    action_space: Any,
):
    """Build a Gymnasium Env from local ``reset``/``step`` objects.

    ``environment_factory`` must create a fresh local environment. Its ``step``
    returns an ``EpisodeResult`` and its ``reset`` returns ``(observation, info)``.
    Import Gymnasium only when this adapter is requested.
    """
    try:
        import gymnasium as gym
        import numpy as np
    except ModuleNotFoundError as exc:
        raise RuntimeError("install Gymnasium with `pip install -e '.[rl]'` to create this adapter") from exc

    class AdaptedEnvironment(gym.Env):
        metadata = {"render_modes": []}

        def __init__(self) -> None:
            super().__init__()
            self.observation_space = observation_space
            self.action_space = action_space
            self.environment = environment_factory()

        def reset(self, *, seed: int | None = None, options: dict | None = None):
            super().reset(seed=seed)
            actual_seed = int(self.np_random.integers(0, 2**32 - 1)) if seed is None else seed
            observation, info = self.environment.reset(seed=actual_seed)
            return _format_observation(observation, self.observation_space, np), dict(info)

        def step(self, action):
            result = self.environment.step(action)
            return (
                _format_observation(result.observation, self.observation_space, np),
                float(result.reward),
                bool(result.terminated),
                bool(result.truncated),
                dict(result.info),
            )

        def close(self) -> None:
            self.environment.close()

    return AdaptedEnvironment()


def _format_observation(observation: Any, space: Any, numpy: Any) -> Any:
    dtype = getattr(space, "dtype", None)
    if dtype is not None:
        return numpy.asarray(observation, dtype=dtype)
    return observation

