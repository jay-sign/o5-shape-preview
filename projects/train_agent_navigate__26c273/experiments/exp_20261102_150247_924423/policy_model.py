"""Neural policy architecture for 12-DoF quadruped terrain locomotion."""
from __future__ import annotations

import torch
import torch.nn as nn
import numpy as np


class QuadrupedLocomotionPolicy(nn.Module):
    """Deep neural network actor-critic for quadruped incline navigation.

    Accepts 48-dimensional observation tensors:
      - Projected gravity vector in torso body frame (3)
      - Torso linear velocity in body frame (3)
      - Torso angular velocity in body frame (3)
      - Joint position deviation from nominal (12)
      - Joint velocities (12)
      - Previous normalized actions (12)
      - Relative 3D displacement vector to target waypoint (3)
    Outputs 12-dimensional joint position target actions in [-1, 1].
    """

    def __init__(self, obs_dim: int = 48, act_dim: int = 12, hidden_dim: int = 128) -> None:
        super().__init__()
        self.obs_dim = obs_dim
        self.act_dim = act_dim
        self.hidden_dim = hidden_dim

        # Multi-layer perceptron actor
        self.actor = nn.Sequential(
            nn.Linear(obs_dim, hidden_dim),
            nn.LayerNorm(hidden_dim),
            nn.Tanh(),
            nn.Linear(hidden_dim, hidden_dim),
            nn.LayerNorm(hidden_dim),
            nn.Tanh(),
            nn.Linear(hidden_dim, act_dim),
            nn.Tanh(),
        )

        # Value critic for PPO
        self.critic = nn.Sequential(
            nn.Linear(obs_dim, hidden_dim),
            nn.LayerNorm(hidden_dim),
            nn.Tanh(),
            nn.Linear(hidden_dim, hidden_dim),
            nn.LayerNorm(hidden_dim),
            nn.Tanh(),
            nn.Linear(hidden_dim, 1),
        )

    def forward(self, obs: torch.Tensor) -> torch.Tensor:
        """Compute deterministic action for given observation."""
        return self.actor(obs)

    def evaluate_state(self, obs: torch.Tensor) -> torch.Tensor:
        """Compute state value estimate."""
        return self.critic(obs)

    def act(self, obs: np.ndarray | torch.Tensor, deterministic: bool = True) -> np.ndarray:
        """Helper for numpy / single observation inference."""
        self.eval()
        with torch.no_grad():
            if isinstance(obs, np.ndarray):
                t = torch.from_numpy(obs).float()
            else:
                t = obs.float()
            if t.dim() == 1:
                t = t.unsqueeze(0)
            action = self.actor(t)
            return action.squeeze(0).cpu().numpy()
