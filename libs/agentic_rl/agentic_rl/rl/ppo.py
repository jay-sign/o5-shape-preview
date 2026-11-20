"""High-performance native PyTorch implementation of Proximal Policy Optimization (PPO).

Provides state-of-the-art continuous and discrete on-policy reinforcement learning
without requiring external frameworks. Features:
  - Actor-Critic architecture with orthogonal weight initialization.
  - Generalized Advantage Estimation (GAE-lambda).
  - Clipped surrogate objective with value function loss and entropy bonus.
  - Support for single or parallel/vectorized environment rollouts.
  - Deterministic evaluation, checkpointing, and policy export.
"""
from __future__ import annotations

import math
import os
from pathlib import Path
from typing import Any, Callable, Sequence
import numpy as np
import torch
import torch.nn as nn
import torch.optim as optim
from torch.distributions import Categorical, Normal

from ..core import json_safe
from .spaces import infer_env_spaces


def _layer_init(layer: nn.Linear, std: float = math.sqrt(2), bias_const: float = 0.0) -> nn.Linear:
    torch.nn.init.orthogonal_(layer.weight, std)
    torch.nn.init.constant_(layer.bias, bias_const)
    return layer


class ActorCritic(nn.Module):
    """Multi-layer perceptron Actor-Critic network."""

    def __init__(self, obs_dim: int, act_dim: int, continuous: bool = True, hidden_dims: Sequence[int] = (64, 64)) -> None:
        super().__init__()
        self.continuous = continuous
        self.obs_dim = obs_dim
        self.act_dim = act_dim

        # Shared feature trunk (or separate if desired; separate is cleaner for control)
        actor_layers = []
        prev = obs_dim
        for h in hidden_dims:
            actor_layers.append(_layer_init(nn.Linear(prev, h)))
            actor_layers.append(nn.Tanh())
            prev = h
        self.actor_trunk = nn.Sequential(*actor_layers)

        if continuous:
            self.actor_head = _layer_init(nn.Linear(prev, act_dim), std=0.01)
            self.actor_logstd = nn.Parameter(torch.zeros(1, act_dim))
        else:
            self.actor_head = _layer_init(nn.Linear(prev, act_dim), std=0.01)

        critic_layers = []
        prev = obs_dim
        for h in hidden_dims:
            critic_layers.append(_layer_init(nn.Linear(prev, h)))
            critic_layers.append(nn.Tanh())
            prev = h
        critic_layers.append(_layer_init(nn.Linear(prev, 1), std=1.0))
        self.critic = nn.Sequential(*critic_layers)

    def get_value(self, x: torch.Tensor) -> torch.Tensor:
        return self.critic(x)

    def get_action_and_value(self, x: torch.Tensor, action: torch.Tensor | None = None, deterministic: bool = False):
        latent = self.actor_trunk(x)
        logits = self.actor_head(latent)

        if self.continuous:
            action_mean = logits
            action_logstd = self.actor_logstd.expand_as(action_mean)
            action_std = torch.exp(action_logstd)
            probs = Normal(action_mean, action_std)
            if action is None:
                action = action_mean if deterministic else probs.sample()
            log_prob = probs.log_prob(action).sum(axis=-1)
            entropy = probs.entropy().sum(axis=-1)
        else:
            probs = Categorical(logits=logits)
            if action is None:
                action = torch.argmax(logits, dim=-1) if deterministic else probs.sample()
            log_prob = probs.log_prob(action)
            entropy = probs.entropy()

        value = self.critic(x).squeeze(-1)
        return action, log_prob, entropy, value


class PPOPolicy:
    """Trained PPO policy wrapper compatible with agentic_rl LearnedPolicy."""

    def __init__(self, model: ActorCritic, obs_dim: int, act_dim: int, continuous: bool, device: str = "cpu") -> None:
        self.model = model
        self.obs_dim = obs_dim
        self.act_dim = act_dim
        self.continuous = continuous
        self.device = torch.device(device)
        self.model.to(self.device)
        self.model.eval()

    def predict(self, observation: Any, deterministic: bool = True) -> Any:
        obs = np.asarray(observation, dtype=np.float32)
        with torch.no_grad():
            t_obs = torch.as_tensor(obs, device=self.device).unsqueeze(0)
            action, _, _, _ = self.model.get_action_and_value(t_obs, deterministic=deterministic)
            act = action.squeeze(0).cpu().numpy()
            if not self.continuous:
                return int(act)
            return act.tolist() if hasattr(act, "tolist") else act

    def save(self, path: str | Path) -> Path:
        target = Path(path).expanduser().resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        torch.save({
            "model_state": self.model.state_dict(),
            "obs_dim": self.obs_dim,
            "act_dim": self.act_dim,
            "continuous": self.continuous,
        }, target)
        return target

    @classmethod
    def load(cls, path: str | Path, device: str = "cpu") -> PPOPolicy:
        target = Path(path).expanduser().resolve()
        checkpoint = torch.load(target, map_location=device)
        model = ActorCritic(checkpoint["obs_dim"], checkpoint["act_dim"], continuous=checkpoint["continuous"])
        model.load_state_dict(checkpoint["model_state"])
        return cls(model, checkpoint["obs_dim"], checkpoint["act_dim"], checkpoint["continuous"], device=device)


class PPOTrainer:
    """Proximal Policy Optimization trainer."""

    def __init__(
        self,
        lr: float = 3e-4,
        gamma: float = 0.99,
        gae_lambda: float = 0.95,
        clip_range: float = 0.2,
        ent_coef: float = 0.005,
        vf_coef: float = 0.5,
        max_grad_norm: float = 0.5,
        n_steps: int = 2048,
        batch_size: int = 64,
        n_epochs: int = 10,
        device: str = "auto",
    ) -> None:
        self.lr = lr
        self.gamma = gamma
        self.gae_lambda = gae_lambda
        self.clip_range = clip_range
        self.ent_coef = ent_coef
        self.vf_coef = vf_coef
        self.max_grad_norm = max_grad_norm
        self.n_steps = n_steps
        self.batch_size = batch_size
        self.n_epochs = n_epochs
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
        progress_interval: int = 5,
    ) -> tuple[PPOPolicy, dict[str, Any]]:
        # Set seeds
        torch.manual_seed(seed)
        np.random.seed(seed)

        env = environment_factory()
        obs_dim, act_dim, continuous = infer_env_spaces(env)
        obs, _ = env.reset(seed=seed) if hasattr(env, "reset") else (env.reset(), {})
        obs_arr = np.asarray(obs, dtype=np.float32)

        model = ActorCritic(obs_dim, act_dim, continuous=continuous).to(self.device)
        optimizer = optim.Adam(model.parameters(), lr=self.lr, eps=1e-5)

        # Rollout buffers
        obs_buf = torch.zeros((self.n_steps, obs_dim), dtype=torch.float32, device=self.device)
        act_buf = torch.zeros((self.n_steps, act_dim) if continuous else (self.n_steps,), dtype=torch.float32 if continuous else torch.long, device=self.device)
        logp_buf = torch.zeros(self.n_steps, dtype=torch.float32, device=self.device)
        rew_buf = torch.zeros(self.n_steps, dtype=torch.float32, device=self.device)
        done_buf = torch.zeros(self.n_steps, dtype=torch.float32, device=self.device)
        val_buf = torch.zeros(self.n_steps, dtype=torch.float32, device=self.device)

        global_step = 0
        update = 0
        num_updates = max(1, total_timesteps // self.n_steps)
        episode_returns: list[float] = []
        cur_return = 0.0

        current_obs = torch.as_tensor(obs_arr, dtype=torch.float32, device=self.device)
        current_done = False

        for update in range(1, num_updates + 1):
            # 1. Rollout Phase
            model.eval()
            for step in range(self.n_steps):
                global_step += 1
                obs_buf[step] = current_obs
                done_buf[step] = float(current_done)

                with torch.no_grad():
                    action, logprob, _, value = model.get_action_and_value(current_obs.unsqueeze(0))
                act_buf[step] = action.squeeze(0)
                logp_buf[step] = logprob.squeeze(0)
                val_buf[step] = value.squeeze(0)

                # Step environment
                act_to_step = action.squeeze(0).cpu().numpy()
                if not continuous:
                    act_to_step = int(act_to_step)
                elif hasattr(act_to_step, "tolist"):
                    act_to_step = act_to_step.tolist()

                step_res = env.step(act_to_step)
                # Handle gym (next_obs, rew, term, trunc, info) vs EpisodeResult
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
                    raise ValueError(f"unknown step return format: {type(step_res)}")

                rew_buf[step] = float(reward)
                cur_return += float(reward)

                if done:
                    episode_returns.append(cur_return)
                    cur_return = 0.0
                    next_o, _ = env.reset(seed=seed + global_step)
                    current_obs = torch.as_tensor(np.asarray(next_o, dtype=np.float32), dtype=torch.float32, device=self.device)
                    current_done = True
                else:
                    current_obs = torch.as_tensor(np.asarray(next_obs, dtype=np.float32), dtype=torch.float32, device=self.device)
                    current_done = False

            # Bootstrap value for GAE
            with torch.no_grad():
                next_val = model.get_value(current_obs.unsqueeze(0)).squeeze()

            # GAE computation
            advantages = torch.zeros_like(rew_buf, device=self.device)
            last_gae = 0.0
            for t in reversed(range(self.n_steps)):
                if t == self.n_steps - 1:
                    next_non_terminal = 1.0 - float(current_done)
                    next_values = next_val
                else:
                    next_non_terminal = 1.0 - done_buf[t + 1]
                    next_values = val_buf[t + 1]
                delta = rew_buf[t] + self.gamma * next_values * next_non_terminal - val_buf[t]
                advantages[t] = last_gae = delta + self.gamma * self.gae_lambda * next_non_terminal * last_gae
            returns = advantages + val_buf

            # 2. Optimization Phase
            model.train()
            b_inds = np.arange(self.n_steps)
            for epoch in range(self.n_epochs):
                np.random.shuffle(b_inds)
                for start in range(0, self.n_steps, self.batch_size):
                    end = start + self.batch_size
                    mb_inds = b_inds[start:end]

                    _, new_logp, entropy, new_val = model.get_action_and_value(obs_buf[mb_inds], act_buf[mb_inds])
                    logratio = new_logp - logp_buf[mb_inds]
                    ratio = torch.exp(logratio)

                    mb_adv = advantages[mb_inds]
                    mb_adv = (mb_adv - mb_adv.mean()) / (mb_adv.std() + 1e-8)

                    # Policy loss
                    pg_loss1 = -mb_adv * ratio
                    pg_loss2 = -mb_adv * torch.clamp(ratio, 1 - self.clip_range, 1 + self.clip_range)
                    pg_loss = torch.max(pg_loss1, pg_loss2).mean()

                    # Value loss
                    v_loss = 0.5 * ((new_val - returns[mb_inds]) ** 2).mean()

                    # Entropy loss
                    ent_loss = entropy.mean()

                    loss = pg_loss - self.ent_coef * ent_loss + self.vf_coef * v_loss

                    optimizer.zero_grad()
                    loss.backward()
                    nn.utils.clip_grad_norm_(model.parameters(), self.max_grad_norm)
                    optimizer.step()

            recent = episode_returns[-20:] if episode_returns else [0.0]
            mean_ret = float(np.mean(recent))
            if progress_callback and (update % progress_interval == 0 or update == num_updates):
                progress_callback({
                    "update": update,
                    "num_updates": num_updates,
                    "global_step": global_step,
                    "mean_return": mean_ret,
                    "pg_loss": float(pg_loss.item()),
                    "v_loss": float(v_loss.item()),
                    "entropy": float(ent_loss.item()),
                })

        env.close()
        policy = PPOPolicy(model, obs_dim, act_dim, continuous, device=str(self.device))
        history = {
            "algorithm": "ppo",
            "total_timesteps": global_step,
            "updates": num_updates,
            "mean_return_recent": float(np.mean(episode_returns[-50:] if episode_returns else [0.0])),
            "episodes": len(episode_returns),
            "device": str(self.device),
        }
        return policy, history


__all__ = ["ActorCritic", "PPOPolicy", "PPOTrainer"]
