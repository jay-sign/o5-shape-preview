"""MuJoCo control environment for training controllers in an MJCF world."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..core import EpisodeResult


class MuJoCoControlEnv:
    """One-agent control loop over an immutable MJCF world.

    Callbacks define task observations, action mapping, reward, termination,
    reset randomization, and optional experiment overlays. The environment
    recompiles from the source ``world.xml`` on each reset, so episode state
    does not leak between training rollouts.

    The callbacks intentionally stay task-specific. This class does not guess
    which sensors are observations or how a normalized policy action maps to
    actuators.
    """

    def __init__(
        self,
        world_xml: str | Path,
        *,
        observe: Callable[[Any, Any], Any],
        apply_action: Callable[[Any, Any, Any], None],
        reward: Callable[[Any, Any, Any], float],
        terminated: Callable[[Any, Any], bool],
        action_repeat: int = 20,
        max_episode_steps: int = 500,
        build_overlay: Callable[[Any, int, Any], None] | None = None,
        reset_state: Callable[[Any, Any, int, Any], None] | None = None,
        diagnostics: Callable[[Any, Any], dict[str, Any]] | None = None,
        observation_space: Any = None,
        action_space: Any = None,
    ) -> None:
        if action_repeat < 1 or max_episode_steps < 1:
            raise ValueError("action_repeat and max_episode_steps must be positive")
        self.world_xml = Path(world_xml).expanduser().resolve()
        if not self.world_xml.is_file():
            raise FileNotFoundError(self.world_xml)
        self.observe_fn = observe
        self.apply_action_fn = apply_action
        self.reward_fn = reward
        self.terminated_fn = terminated
        self.action_repeat = action_repeat
        self.max_episode_steps = max_episode_steps
        self.build_overlay_fn = build_overlay
        self.reset_state_fn = reset_state
        self.diagnostics_fn = diagnostics
        self.observation_space = observation_space
        self.action_space = action_space
        self.model = None
        self.data = None
        self.step_count = 0

    def reset(self, *, seed: int) -> tuple[Any, dict[str, Any]]:
        try:
            import mujoco
            import numpy as np
        except ModuleNotFoundError as exc:
            raise RuntimeError("install the optional MuJoCo dependency with `pip install -e '.[physics]'`") from exc
        if not self.world_xml.is_file():
            raise FileNotFoundError(self.world_xml)
        self.close()
        spec = mujoco.MjSpec.from_file(str(self.world_xml))
        rng = np.random.default_rng(seed)
        if self.build_overlay_fn:
            self.build_overlay_fn(spec, seed, rng)
        self.model = spec.compile()
        self.data = mujoco.MjData(self.model)
        mujoco.mj_resetData(self.model, self.data)
        if self.reset_state_fn:
            self.reset_state_fn(self.model, self.data, seed, rng)
        mujoco.mj_forward(self.model, self.data)
        self.step_count = 0
        return self.observe_fn(self.model, self.data), {
            "seed": seed,
            "world_xml": str(self.world_xml),
            "physics_timestep_s": float(self.model.opt.timestep),
        }

    def step(self, action: Any) -> EpisodeResult:
        if self.model is None or self.data is None:
            raise RuntimeError("call reset(seed=...) before step(action)")
        import mujoco
        import numpy as np

        for _ in range(self.action_repeat):
            self.apply_action_fn(self.model, self.data, action)
            mujoco.mj_step(self.model, self.data)
            if not (np.isfinite(self.data.qpos).all() and np.isfinite(self.data.qvel).all()):
                raise FloatingPointError("MuJoCo state contains non-finite qpos or qvel")
            if self.terminated_fn(self.model, self.data):
                break

        self.step_count += 1
        observation = self.observe_fn(self.model, self.data)
        reward = float(self.reward_fn(self.model, self.data, action))
        terminated = bool(self.terminated_fn(self.model, self.data))
        truncated = self.step_count >= self.max_episode_steps and not terminated
        info = self.diagnostics_fn(self.model, self.data) if self.diagnostics_fn else {}
        info = dict(info)
        info.update({"policy_step": self.step_count, "simulation_time_s": float(self.data.time)})
        return EpisodeResult(observation, reward, terminated, truncated, info)

    def close(self) -> None:
        self.data = None
        self.model = None

    def gymnasium(self):
        """Return a Gymnasium wrapper for SB3 or another compatible trainer."""
        if self.observation_space is None or self.action_space is None:
            raise ValueError("set observation_space and action_space to create a Gymnasium adapter")
        from ..adapters.gymnasium import to_gymnasium

        def fresh_environment():
            return MuJoCoControlEnv(
                self.world_xml,
                observe=self.observe_fn,
                apply_action=self.apply_action_fn,
                reward=self.reward_fn,
                terminated=self.terminated_fn,
                action_repeat=self.action_repeat,
                max_episode_steps=self.max_episode_steps,
                build_overlay=self.build_overlay_fn,
                reset_state=self.reset_state_fn,
                diagnostics=self.diagnostics_fn,
                observation_space=self.observation_space,
                action_space=self.action_space,
            )

        return to_gymnasium(
            fresh_environment,
            observation_space=self.observation_space,
            action_space=self.action_space,
        )


__all__ = ["MuJoCoControlEnv"]

