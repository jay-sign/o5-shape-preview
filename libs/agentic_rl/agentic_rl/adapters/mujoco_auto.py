"""Autonomous MuJoCo world binding with automatic space derivation and domain randomization."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable
import numpy as np

from ..core import EpisodeResult


@dataclass
class DomainRandomizationConfig:
    """Settings for domain randomization during environment reset."""

    randomize_friction: bool = False
    friction_range: tuple[float, float] = (0.5, 1.5)
    randomize_damping: bool = False
    damping_range: tuple[float, float] = (0.8, 1.2)
    randomize_mass: bool = False
    mass_range: tuple[float, float] = (0.9, 1.1)


class AutoMuJoCoEnv:
    """Autonomous MuJoCo environment that auto-derives observation and action spaces."""

    def __init__(
        self,
        model_source: str | Path,
        *,
        reward_fn: Callable[[Any, Any, np.ndarray], float] | None = None,
        terminate_fn: Callable[[Any, Any], bool] | None = None,
        action_repeat: int = 1,
        max_episode_steps: int = 500,
        domain_randomization: DomainRandomizationConfig | None = None,
    ) -> None:
        try:
            import mujoco
        except ImportError as exc:
            raise RuntimeError("MuJoCo is required for AutoMuJoCoEnv") from exc

        self.mujoco = mujoco
        self.action_repeat = max(1, int(action_repeat))
        self.max_episode_steps = max(1, int(max_episode_steps))
        self.reward_fn = reward_fn
        self.terminate_fn = terminate_fn
        self.dr_config = domain_randomization or DomainRandomizationConfig()

        # Load model from file path or XML string
        source_str = str(model_source)
        if source_str.strip().startswith("<mujoco"):
            self.model = mujoco.MjModel.from_xml_string(source_str)
        else:
            path = Path(model_source).expanduser().resolve()
            if not path.is_file():
                raise FileNotFoundError(f"MuJoCo model file not found: {path}")
            self.model = mujoco.MjModel.from_xml_path(str(path))

        self.data = mujoco.MjData(self.model)

        # Cache baseline physical parameters for domain randomization
        self._orig_geom_friction = np.copy(self.model.geom_friction)
        self._orig_dof_damping = np.copy(self.model.dof_damping)
        self._orig_body_mass = np.copy(self.model.body_mass)

        # Auto-derive spaces
        self.obs_dim = self.model.nq + self.model.nv + self.model.nsensordata
        self.observation_dim = self.obs_dim
        self.act_dim = self.model.nu
        self.action_dim = self.act_dim

        # Control limits
        self.ctrl_ranges = np.copy(self.model.actuator_ctrlrange)
        self.has_ctrl_limits = np.any(self.model.actuator_ctrllimited)

        self._step_count = 0
        self._rng = np.random.default_rng()

    def reset(self, *, seed: int | None = None) -> tuple[np.ndarray, dict[str, Any]]:
        """Reset the physical simulation and apply domain randomization if configured."""
        if seed is not None:
            self._rng = np.random.default_rng(seed)

        self.mujoco.mj_resetData(self.model, self.data)
        self._step_count = 0

        # Apply domain randomization
        if self.dr_config.randomize_friction:
            scale = self._rng.uniform(*self.dr_config.friction_range, size=self._orig_geom_friction.shape)
            self.model.geom_friction[:] = self._orig_geom_friction * scale

        if self.dr_config.randomize_damping:
            scale = self._rng.uniform(*self.dr_config.damping_range, size=self._orig_dof_damping.shape)
            self.model.dof_damping[:] = self._orig_dof_damping * scale

        if self.dr_config.randomize_mass:
            scale = self._rng.uniform(*self.dr_config.mass_range, size=self._orig_body_mass.shape)
            self.model.body_mass[:] = self._orig_body_mass * scale

        # Step forward once to resolve kinematics
        self.mujoco.mj_forward(self.model, self.data)
        obs = self._observe()
        return obs, {"step": 0}

    def _observe(self) -> np.ndarray:
        parts = [np.asarray(self.data.qpos, dtype=np.float32), np.asarray(self.data.qvel, dtype=np.float32)]
        if self.model.nsensordata > 0:
            parts.append(np.asarray(self.data.sensordata, dtype=np.float32))
        return np.concatenate(parts)

    def step(self, action: Any) -> EpisodeResult:
        """Apply control actuators and step physics."""
        act_arr = np.asarray(action, dtype=np.float32).flatten()
        if len(act_arr) != self.act_dim:
            raise ValueError(f"action dimension mismatch: expected {self.act_dim}, got {len(act_arr)}")

        # Clip action to actuator control range if configured
        if self.has_ctrl_limits:
            for i in range(self.act_dim):
                if self.model.actuator_ctrllimited[i]:
                    low, high = self.ctrl_ranges[i]
                    act_arr[i] = np.clip(act_arr[i], low, high)

        self.data.ctrl[: self.act_dim] = act_arr

        # Step simulation action_repeat times
        for _ in range(self.action_repeat):
            self.mujoco.mj_step(self.model, self.data)

        self._step_count += 1
        obs = self._observe()

        # Compute reward
        if self.reward_fn is not None:
            reward = float(self.reward_fn(self.model, self.data, act_arr))
        else:
            # Default alive bonus
            reward = 1.0

        # Check termination
        if self.terminate_fn is not None:
            terminated = bool(self.terminate_fn(self.model, self.data))
        else:
            terminated = False

        truncated = self._step_count >= self.max_episode_steps

        return EpisodeResult(
            observation=obs,
            reward=reward,
            terminated=terminated,
            truncated=truncated,
            info={"step": self._step_count},
        )

    def close(self) -> None:
        pass


__all__ = ["AutoMuJoCoEnv", "DomainRandomizationConfig"]
