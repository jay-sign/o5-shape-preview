"""Neural policy architecture for 12-DoF continuous quadruped locomotion."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Sequence
import numpy as np
import torch
import torch.nn as nn


def _init_layer(layer: nn.Linear, gain: float = math.sqrt(2), bias_val: float = 0.0) -> nn.Linear:
    nn.init.orthogonal_(layer.weight, gain=gain)
    nn.init.constant_(layer.bias, bias_val)
    return layer


class QuadrupedLocomotionPolicy(nn.Module):
    """Continuous Actor-Critic policy for 12-DoF quadruped terrain navigation.

    Accepts 48-dimensional proprioceptive observation:
      - Projected gravity vector in torso body frame (3)
      - Torso linear velocity in body frame (3)
      - Torso angular velocity in body frame (3)
      - Joint position deviations from nominal stance (12)
      - Joint velocities (12)
      - Previous normalized actions (12)
      - Relative 3D displacement vector to target waypoint in body frame (3)
    Outputs 12 continuous normalized joint position target offsets in [-1, 1].
    """

    def __init__(
        self,
        obs_dim: int = 48,
        act_dim: int = 12,
        hidden_dims: Sequence[int] = (256, 256),
    ) -> None:
        super().__init__()
        self.obs_dim = obs_dim
        self.act_dim = act_dim
        self.hidden_dims = tuple(hidden_dims)

        # Actor trunk
        actor_layers: list[nn.Module] = []
        prev_dim = obs_dim
        for h in hidden_dims:
            actor_layers.append(_init_layer(nn.Linear(prev_dim, h), gain=math.sqrt(2)))
            actor_layers.append(nn.LayerNorm(h))
            actor_layers.append(nn.Tanh())
            prev_dim = h
        actor_layers.append(_init_layer(nn.Linear(prev_dim, act_dim), gain=0.01))
        actor_layers.append(nn.Tanh())
        self.actor = nn.Sequential(*actor_layers)

        # Critic trunk
        critic_layers: list[nn.Module] = []
        prev_dim = obs_dim
        for h in hidden_dims:
            critic_layers.append(_init_layer(nn.Linear(prev_dim, h), gain=math.sqrt(2)))
            critic_layers.append(nn.LayerNorm(h))
            critic_layers.append(nn.Tanh())
            prev_dim = h
        critic_layers.append(_init_layer(nn.Linear(prev_dim, 1), gain=1.0))
        self.critic = nn.Sequential(*critic_layers)

    def forward(self, obs: torch.Tensor) -> torch.Tensor:
        """Compute deterministic actor actions in [-1, 1]."""
        return self.actor(obs)

    def evaluate_state(self, obs: torch.Tensor) -> torch.Tensor:
        """Estimate state value V(s)."""
        return self.critic(obs)

    def act(self, obs: np.ndarray | torch.Tensor, deterministic: bool = True) -> np.ndarray:
        """Inference hook producing numpy actions."""
        if isinstance(obs, np.ndarray):
            t_obs = torch.as_tensor(obs, dtype=torch.float32).unsqueeze(0)
        else:
            t_obs = obs if obs.dim() > 1 else obs.unsqueeze(0)

        with torch.no_grad():
            action = self.actor(t_obs).squeeze(0).cpu().numpy()
        return action

    def save(self, path: str | Path) -> Path:
        target = Path(path).expanduser().resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        torch.save({
            "model_state": self.state_dict(),
            "obs_dim": self.obs_dim,
            "act_dim": self.act_dim,
            "hidden_dims": self.hidden_dims,
        }, target)
        return target

    @classmethod
    def load(cls, path: str | Path, device: str = "cpu") -> QuadrupedLocomotionPolicy:
        target = Path(path).expanduser().resolve()
        ckpt = torch.load(target, map_location=device)
        if isinstance(ckpt, dict) and "model_state" in ckpt:
            model = cls(ckpt["obs_dim"], ckpt["act_dim"], ckpt.get("hidden_dims", (256, 256)))
            model.load_state_dict(ckpt["model_state"])
        elif isinstance(ckpt, dict) and "actor" in ckpt:
            model = cls()
            model.load_state_dict(ckpt)
        elif isinstance(ckpt, QuadrupedLocomotionPolicy):
            model = ckpt
        else:
            model = cls()
            model.load_state_dict(ckpt)
        model.to(torch.device(device))
        model.eval()
        return model
