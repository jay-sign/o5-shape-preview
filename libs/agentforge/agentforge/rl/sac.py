"""Native PyTorch implementation of Soft Actor-Critic (SAC).

Provides sample-efficient off-policy reinforcement learning for continuous control:
  - Twin Q-networks to mitigate overestimation bias.
  - Squashed Gaussian stochastic actor with reparameterization trick.
  - Automatic entropy temperature adjustment (alpha tuning).
  - Polyak target network averaging.
  - High-performance replay buffer with vectorization.
"""
from __future__ import annotations

import copy
import math
from pathlib import Path
from typing import Any, Callable, Sequence
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
import torch.optim as optim
from torch.distributions import Normal


from .spaces import infer_env_spaces


def _mlp(dims: Sequence[int], activation: type[nn.Module] = nn.ReLU) -> nn.Sequential:
    layers = []
    for i in range(len(dims) - 1):
        layers.append(nn.Linear(dims[i], dims[i + 1]))
        if i < len(dims) - 2:
            layers.append(activation())
    return nn.Sequential(*layers)


class SquashedGaussianActor(nn.Module):
    """Actor network outputting squashed Gaussian actions in [-act_limit, act_limit]."""

    LOG_STD_MIN = -20
    LOG_STD_MAX = 2

    def __init__(self, obs_dim: int, act_dim: int, act_limit: float = 1.0, hidden_dims: Sequence[int] = (256, 256)) -> None:
        super().__init__()
        self.net = _mlp([obs_dim, *hidden_dims, hidden_dims[-1]])
        self.mu_layer = nn.Linear(hidden_dims[-1], act_dim)
        self.log_std_layer = nn.Linear(hidden_dims[-1], act_dim)
        self.act_limit = act_limit

    def forward(self, obs: torch.Tensor, deterministic: bool = False, with_logprob: bool = True):
        net_out = F.relu(self.net(obs))
        mu = self.mu_layer(net_out)
        log_std = torch.clamp(self.log_std_layer(net_out), self.LOG_STD_MIN, self.LOG_STD_MAX)
        std = torch.exp(log_std)

        dist = Normal(mu, std)
        if deterministic:
            u = mu
        else:
            u = dist.rsample()

        action = torch.tanh(u) * self.act_limit

        if with_logprob:
            # Enforcing action bound log-likelihood correction formula
            logprob = dist.log_prob(u) - torch.log(self.act_limit * (1 - torch.tanh(u).pow(2)) + 1e-6)
            logprob = logprob.sum(dim=-1, keepdim=True)
        else:
            logprob = None

        return action, logprob


class TwinQCritic(nn.Module):
    """Twin Q-network to prevent value overestimation."""

    def __init__(self, obs_dim: int, act_dim: int, hidden_dims: Sequence[int] = (256, 256)) -> None:
        super().__init__()
        self.q1 = _mlp([obs_dim + act_dim, *hidden_dims, 1])
        self.q2 = _mlp([obs_dim + act_dim, *hidden_dims, 1])

    def forward(self, obs: torch.Tensor, act: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        x = torch.cat([obs, act], dim=-1)
        return self.q1(x), self.q2(x)


class ReplayBuffer:
    """Efficient cyclic replay buffer for off-policy transitions."""

    def __init__(self, obs_dim: int, act_dim: int, capacity: int = 100_000, device: torch.device = torch.device("cpu")) -> None:
        self.capacity = capacity
        self.device = device
        self.ptr = 0
        self.size = 0

        self.obs = np.zeros((capacity, obs_dim), dtype=np.float32)
        self.act = np.zeros((capacity, act_dim), dtype=np.float32)
        self.rew = np.zeros((capacity, 1), dtype=np.float32)
        self.next_obs = np.zeros((capacity, obs_dim), dtype=np.float32)
        self.done = np.zeros((capacity, 1), dtype=np.float32)

    def store(self, obs: np.ndarray, act: np.ndarray, rew: float, next_obs: np.ndarray, done: bool) -> None:
        self.obs[self.ptr] = obs
        self.act[self.ptr] = act
        self.rew[self.ptr] = rew
        self.next_obs[self.ptr] = next_obs
        self.done[self.ptr] = float(done)
        self.ptr = (self.ptr + 1) % self.capacity
        self.size = min(self.size + 1, self.capacity)

    def sample_batch(self, batch_size: int) -> dict[str, torch.Tensor]:
        idxs = np.random.randint(0, self.size, size=batch_size)
        return {
            "obs": torch.as_tensor(self.obs[idxs], dtype=torch.float32, device=self.device),
            "act": torch.as_tensor(self.act[idxs], dtype=torch.float32, device=self.device),
            "rew": torch.as_tensor(self.rew[idxs], dtype=torch.float32, device=self.device),
            "next_obs": torch.as_tensor(self.next_obs[idxs], dtype=torch.float32, device=self.device),
            "done": torch.as_tensor(self.done[idxs], dtype=torch.float32, device=self.device),
        }


class SACPolicy:
    """Trained SAC policy."""

    def __init__(self, actor: SquashedGaussianActor, obs_dim: int, act_dim: int, device: str = "cpu") -> None:
        self.actor = actor
        self.obs_dim = obs_dim
        self.act_dim = act_dim
        self.device = torch.device(device)
        self.actor.to(self.device)
        self.actor.eval()

    def predict(self, observation: Any, deterministic: bool = True) -> Any:
        obs = np.asarray(observation, dtype=np.float32)
        with torch.no_grad():
            t_obs = torch.as_tensor(obs, device=self.device).unsqueeze(0)
            action, _ = self.actor(t_obs, deterministic=deterministic, with_logprob=False)
            act = action.squeeze(0).cpu().numpy()
            return act.tolist() if hasattr(act, "tolist") else act

    def save(self, path: str | Path) -> Path:
        target = Path(path).expanduser().resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        torch.save({
            "actor_state": self.actor.state_dict(),
            "obs_dim": self.obs_dim,
            "act_dim": self.act_dim,
            "act_limit": self.actor.act_limit,
        }, target)
        return target

    @classmethod
    def load(cls, path: str | Path, device: str = "cpu") -> SACPolicy:
        target = Path(path).expanduser().resolve()
        checkpoint = torch.load(target, map_location=device)
        actor = SquashedGaussianActor(checkpoint["obs_dim"], checkpoint["act_dim"], act_limit=checkpoint.get("act_limit", 1.0))
        actor.load_state_dict(checkpoint["actor_state"])
        return cls(actor, checkpoint["obs_dim"], checkpoint["act_dim"], device=device)


class SACTrainer:
    """Soft Actor-Critic Trainer for continuous control."""

    def __init__(
        self,
        lr: float = 3e-4,
        gamma: float = 0.99,
        tau: float = 0.005,
        alpha: float = 0.2,
        auto_alpha: bool = True,
        buffer_size: int = 100_000,
        batch_size: int = 128,
        start_steps: int = 1000,
        update_after: int = 1000,
        update_every: int = 1,
        device: str = "auto",
    ) -> None:
        self.lr = lr
        self.gamma = gamma
        self.tau = tau
        self.alpha_val = alpha
        self.auto_alpha = auto_alpha
        self.buffer_size = buffer_size
        self.batch_size = batch_size
        self.start_steps = start_steps
        self.update_after = update_after
        self.update_every = update_every
        if device == "auto":
            self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        else:
            self.device = torch.device(device)

    def fit(
        self,
        environment_factory: Callable[[], Any],
        *,
        total_timesteps: int = 50_000,
        seed: int = 42,
        progress_callback: Callable[[dict[str, Any]], None] | None = None,
        progress_interval: int = 1000,
    ) -> tuple[SACPolicy, dict[str, Any]]:
        torch.manual_seed(seed)
        np.random.seed(seed)

        env = environment_factory()
        obs_dim, act_dim, _ = infer_env_spaces(env)
        obs, _ = env.reset(seed=seed) if hasattr(env, "reset") else (env.reset(), {})
        obs_arr = np.asarray(obs, dtype=np.float32)

        actor = SquashedGaussianActor(obs_dim, act_dim).to(self.device)
        critic = TwinQCritic(obs_dim, act_dim).to(self.device)
        critic_target = copy.deepcopy(critic).to(self.device)
        for p in critic_target.parameters():
            p.requires_grad = False

        actor_optimizer = optim.Adam(actor.parameters(), lr=self.lr)
        critic_optimizer = optim.Adam(critic.parameters(), lr=self.lr)

        # Automatic entropy tuning
        if self.auto_alpha:
            target_entropy = -float(act_dim)
            log_alpha = torch.zeros(1, requires_grad=True, device=self.device)
            alpha_optimizer = optim.Adam([log_alpha], lr=self.lr)
            alpha = log_alpha.exp()
        else:
            target_entropy = None
            log_alpha = None
            alpha_optimizer = None
            alpha = torch.tensor(self.alpha_val, device=self.device)

        buffer = ReplayBuffer(obs_dim, act_dim, capacity=self.buffer_size, device=self.device)

        episode_returns: list[float] = []
        cur_return = 0.0
        cur_obs = obs_arr

        for t in range(1, total_timesteps + 1):
            if t <= self.start_steps:
                action = np.random.uniform(-1.0, 1.0, size=act_dim).astype(np.float32)
            else:
                with torch.no_grad():
                    a, _ = actor(torch.as_tensor(cur_obs, device=self.device).unsqueeze(0), deterministic=False)
                    action = a.squeeze(0).cpu().numpy()

            # Step environment
            step_res = env.step(action.tolist() if hasattr(action, "tolist") else action)
            if hasattr(step_res, "observation"):
                next_obs = step_res.observation
                reward = step_res.reward
                done = step_res.terminated or step_res.truncated
            elif isinstance(step_res, tuple) and len(step_res) == 5:
                next_obs, reward, term, trunc, _ = step_res
                done = term or trunc
            elif isinstance(step_res, tuple) and len(step_res) == 4:
                next_obs, reward, done, _ = step_res
            else:
                raise ValueError("unknown environment return")

            next_obs_arr = np.asarray(next_obs, dtype=np.float32)
            cur_return += float(reward)
            buffer.store(cur_obs, action, float(reward), next_obs_arr, done)
            cur_obs = next_obs_arr

            if done:
                episode_returns.append(cur_return)
                cur_return = 0.0
                next_o, _ = env.reset(seed=seed + t) if hasattr(env, "reset") else (env.reset(), {})
                cur_obs = np.asarray(next_o, dtype=np.float32)

            # Gradient update
            if t >= self.update_after and t % self.update_every == 0 and buffer.size >= self.batch_size:
                batch = buffer.sample_batch(self.batch_size)

                # Critic Update
                with torch.no_grad():
                    next_actions, next_logp = actor(batch["next_obs"])
                    q1_targ, q2_targ = critic_target(batch["next_obs"], next_actions)
                    min_q_targ = torch.min(q1_targ, q2_targ) - alpha * next_logp
                    target_q = batch["rew"] + (1.0 - batch["done"]) * self.gamma * min_q_targ

                q1, q2 = critic(batch["obs"], batch["act"])
                q_loss = F.mse_loss(q1, target_q) + F.mse_loss(q2, target_q)

                critic_optimizer.zero_grad()
                q_loss.backward()
                critic_optimizer.step()

                # Actor Update
                for p in critic.parameters():
                    p.requires_grad = False

                actions_pi, logp_pi = actor(batch["obs"])
                q1_pi, q2_pi = critic(batch["obs"], actions_pi)
                min_q_pi = torch.min(q1_pi, q2_pi)
                actor_loss = (alpha * logp_pi - min_q_pi).mean()

                actor_optimizer.zero_grad()
                actor_loss.backward()
                actor_optimizer.step()

                for p in critic.parameters():
                    p.requires_grad = True

                # Alpha update
                if self.auto_alpha and alpha_optimizer is not None:
                    alpha_loss = -(log_alpha * (logp_pi + target_entropy).detach()).mean()
                    alpha_optimizer.zero_grad()
                    alpha_loss.backward()
                    alpha_optimizer.step()
                    alpha = log_alpha.exp()

                # Soft target update
                with torch.no_grad():
                    for param, target_param in zip(critic.parameters(), critic_target.parameters()):
                        target_param.data.mul_(1.0 - self.tau)
                        target_param.data.add_(self.tau * param.data)

            if progress_callback and (t % progress_interval == 0 or t == total_timesteps):
                recent = episode_returns[-10:] if episode_returns else [0.0]
                progress_callback({
                    "step": t,
                    "total_timesteps": total_timesteps,
                    "mean_return": float(np.mean(recent)),
                    "episodes": len(episode_returns),
                    "alpha": float(alpha.item()) if isinstance(alpha, torch.Tensor) else float(alpha),
                })

        env.close()
        policy = SACPolicy(actor, obs_dim, act_dim, device=str(self.device))
        history = {
            "algorithm": "sac",
            "total_timesteps": total_timesteps,
            "mean_return_recent": float(np.mean(episode_returns[-20:] if episode_returns else [0.0])),
            "episodes": len(episode_returns),
            "device": str(self.device),
        }
        return policy, history


__all__ = ["SquashedGaussianActor", "TwinQCritic", "ReplayBuffer", "SACPolicy", "SACTrainer"]
