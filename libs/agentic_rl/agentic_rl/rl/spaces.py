"""Space inference helpers for RL environments without mandatory Gymnasium."""
from __future__ import annotations

from typing import Any
import numpy as np


def infer_env_spaces(env: Any) -> tuple[int, int, bool]:
    """Infer (obs_dim, act_dim, continuous) from an environment instance.

    Works gracefully across:
      - Gymnasium / Gym environments
      - Native SingleAgentEnvironment implementations
      - Duck-typed space attributes
    """
    # 1. Observation dimension
    obs_dim = None
    if hasattr(env, "observation_dim"):
        obs_dim = int(env.observation_dim)
    elif hasattr(env, "observation_space"):
        obs_space = env.observation_space
        if hasattr(obs_space, "shape") and obs_space.shape is not None and len(obs_space.shape) > 0:
            obs_dim = int(np.prod(obs_space.shape))
        elif hasattr(obs_space, "n"):
            obs_dim = int(obs_space.n)

    # 2. Action dimension & continuity
    act_dim = None
    continuous = None

    if hasattr(env, "action_dim"):
        act_dim = int(env.action_dim)
        continuous = True
    elif hasattr(env, "action_count"):
        act_dim = int(env.action_count)
        continuous = False
    elif hasattr(env, "action_space"):
        act_space = env.action_space
        if hasattr(act_space, "shape") and act_space.shape is not None and len(act_space.shape) > 0:
            continuous = True
            act_dim = int(np.prod(act_space.shape))
        elif hasattr(act_space, "n"):
            continuous = False
            act_dim = int(act_space.n)

    # 3. Try gymnasium adapter if available
    if (obs_dim is None or act_dim is None) and hasattr(env, "gymnasium"):
        try:
            g = env.gymnasium()
            if obs_dim is None and hasattr(g, "observation_space"):
                obs_dim = int(np.prod(g.observation_space.shape))
            if act_dim is None and hasattr(g, "action_space"):
                if hasattr(g.action_space, "shape") and g.action_space.shape is not None and len(g.action_space.shape) > 0:
                    continuous = True
                    act_dim = int(np.prod(g.action_space.shape))
                elif hasattr(g.action_space, "n"):
                    continuous = False
                    act_dim = int(g.action_space.n)
        except Exception:
            pass

    # 4. Fallback reset probe if obs_dim still unknown
    if obs_dim is None:
        try:
            sample_obs, _ = env.reset(seed=0)
            arr = np.asarray(sample_obs, dtype=np.float32)
            obs_dim = arr.shape[0] if arr.ndim > 0 else 1
        except Exception:
            obs_dim = 4

    # Default action space if not detected
    if act_dim is None:
        act_dim = 1
        continuous = True

    return obs_dim, act_dim, bool(continuous)


__all__ = ["infer_env_spaces"]
