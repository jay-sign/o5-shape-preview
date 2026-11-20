"""Vectorized environment execution for high-throughput RL rollouts."""
from __future__ import annotations

from abc import ABC, abstractmethod
import multiprocessing as mp
from typing import Any, Callable, Sequence
import numpy as np


class VectorEnv(ABC):
    """Abstract interface for vectorized environments."""

    def __init__(self, num_envs: int) -> None:
        self.num_envs = num_envs

    @abstractmethod
    def reset(self, *, seed: int | Sequence[int] | None = None) -> tuple[np.ndarray, list[dict[str, Any]]]:
        """Reset all environments and return batched observations and infos."""

    @abstractmethod
    def step(self, actions: Any) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, list[dict[str, Any]]]:
        """Step all environments.

        Returns:
            (observations, rewards, terminateds, truncateds, infos)
            where all arrays have shape (num_envs, ...).
        """

    @abstractmethod
    def close(self) -> None:
        """Close all environments."""


def _step_env(env: Any, action: Any) -> tuple[Any, float, bool, bool, dict[str, Any]]:
    """Uniformly step an environment whether it adheres to gym or EpisodeResult."""
    res = env.step(action)
    if hasattr(res, "observation"):
        return res.observation, float(res.reward), bool(res.terminated), bool(res.truncated), dict(res.info)
    if isinstance(res, tuple) and len(res) == 5:
        obs, rew, term, trunc, info = res
        return obs, float(rew), bool(term), bool(trunc), dict(info)
    if isinstance(res, tuple) and len(res) == 4:
        obs, rew, done, info = res
        return obs, float(rew), bool(done), False, dict(info)
    raise ValueError(f"unsupported step return: {type(res)}")


def _reset_env(env: Any, seed: int | None = None) -> tuple[Any, dict[str, Any]]:
    """Uniformly reset an environment."""
    if seed is not None:
        try:
            res = env.reset(seed=seed)
        except TypeError:
            res = env.reset()
    else:
        res = env.reset()
    if isinstance(res, tuple) and len(res) == 2:
        return res[0], dict(res[1])
    return res, {}


class SyncVectorEnv(VectorEnv):
    """Synchronous vectorized environment running in the main process."""

    def __init__(self, env_factories: Sequence[Callable[[], Any]]) -> None:
        super().__init__(len(env_factories))
        self.envs = [factory() for factory in env_factories]
        self._closed = False

    def reset(self, *, seed: int | Sequence[int] | None = None) -> tuple[np.ndarray, list[dict[str, Any]]]:
        if isinstance(seed, (int, np.integer)):
            seeds = [int(seed) + i for i in range(self.num_envs)]
        elif isinstance(seed, (list, tuple)):
            seeds = list(seed)
        else:
            seeds = [None] * self.num_envs

        observations, infos = [], []
        for env, s in zip(self.envs, seeds):
            obs, info = _reset_env(env, s)
            observations.append(obs)
            infos.append(info)
        return np.asarray(observations, dtype=np.float32), infos

    def step(self, actions: Any) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, list[dict[str, Any]]]:
        act_list = actions if isinstance(actions, (list, tuple, np.ndarray)) else [actions] * self.num_envs
        obs_list, rew_list, term_list, trunc_list, info_list = [], [], [], [], []

        for i, (env, act) in enumerate(zip(self.envs, act_list)):
            # convert 1-element arrays to scalar if needed
            if isinstance(act, np.ndarray) and act.ndim == 0:
                act = act.item()
            elif isinstance(act, np.ndarray) and act.size == 1:
                # keep as is or unpack depending on env
                pass

            obs, rew, term, trunc, info = _step_env(env, act)
            if term or trunc:
                info["terminal_observation"] = obs
                obs, reset_info = _reset_env(env)
                info["reset_info"] = reset_info

            obs_list.append(obs)
            rew_list.append(rew)
            term_list.append(term)
            trunc_list.append(trunc)
            info_list.append(info)

        return (
            np.asarray(obs_list, dtype=np.float32),
            np.asarray(rew_list, dtype=np.float32),
            np.asarray(term_list, dtype=bool),
            np.asarray(trunc_list, dtype=bool),
            info_list,
        )

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        for env in self.envs:
            close = getattr(env, "close", None)
            if callable(close):
                close()


def _worker(pipe: mp.connection.Connection, env_factory: Callable[[], Any]) -> None:
    """Worker process for AsyncVectorEnv."""
    env = env_factory()
    try:
        while True:
            cmd, data = pipe.recv()
            if cmd == "step":
                obs, rew, term, trunc, info = _step_env(env, data)
                if term or trunc:
                    info["terminal_observation"] = obs
                    obs, _ = _reset_env(env)
                pipe.send((obs, rew, term, trunc, info))
            elif cmd == "reset":
                obs, info = _reset_env(env, data)
                pipe.send((obs, info))
            elif cmd == "close":
                close = getattr(env, "close", None)
                if callable(close):
                    close()
                pipe.close()
                break
            else:
                raise ValueError(f"unknown worker command: {cmd}")
    except Exception as exc:
        pipe.send(("error", str(exc)))
    finally:
        close = getattr(env, "close", None)
        if callable(close):
            close()


class AsyncVectorEnv(VectorEnv):
    """Asynchronous vectorized environment using multiprocessing workers."""

    def __init__(self, env_factories: Sequence[Callable[[], Any]]) -> None:
        super().__init__(len(env_factories))
        self.ctx = mp.get_context("spawn")
        self.pipes: list[mp.connection.Connection] = []
        self.workers: list[mp.Process] = []
        self._closed = False

        for factory in env_factories:
            parent_pipe, child_pipe = self.ctx.Pipe()
            proc = self.ctx.Process(target=_worker, args=(child_pipe, factory), daemon=True)
            proc.start()
            child_pipe.close()
            self.pipes.append(parent_pipe)
            self.workers.append(proc)

    def reset(self, *, seed: int | Sequence[int] | None = None) -> tuple[np.ndarray, list[dict[str, Any]]]:
        if isinstance(seed, (int, np.integer)):
            seeds = [int(seed) + i for i in range(self.num_envs)]
        elif isinstance(seed, (list, tuple)):
            seeds = list(seed)
        else:
            seeds = [None] * self.num_envs

        for pipe, s in zip(self.pipes, seeds):
            pipe.send(("reset", s))

        observations, infos = [], []
        for pipe in self.pipes:
            res = pipe.recv()
            if isinstance(res, tuple) and res[0] == "error":
                raise RuntimeError(f"worker error: {res[1]}")
            obs, info = res
            observations.append(obs)
            infos.append(info)
        return np.asarray(observations, dtype=np.float32), infos

    def step(self, actions: Any) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, list[dict[str, Any]]]:
        act_list = actions if isinstance(actions, (list, tuple, np.ndarray)) else [actions] * self.num_envs
        for pipe, act in zip(self.pipes, act_list):
            if isinstance(act, np.ndarray) and act.ndim == 0:
                act = act.item()
            pipe.send(("step", act))

        obs_list, rew_list, term_list, trunc_list, info_list = [], [], [], [], []
        for pipe in self.pipes:
            res = pipe.recv()
            if isinstance(res, tuple) and res[0] == "error":
                raise RuntimeError(f"worker error: {res[1]}")
            obs, rew, term, trunc, info = res
            obs_list.append(obs)
            rew_list.append(rew)
            term_list.append(term)
            trunc_list.append(trunc)
            info_list.append(info)

        return (
            np.asarray(obs_list, dtype=np.float32),
            np.asarray(rew_list, dtype=np.float32),
            np.asarray(term_list, dtype=bool),
            np.asarray(trunc_list, dtype=bool),
            info_list,
        )

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        for pipe in self.pipes:
            try:
                pipe.send(("close", None))
            except (BrokenPipeError, OSError):
                pass
        for proc in self.workers:
            proc.join(timeout=1.0)
            if proc.is_alive():
                proc.terminate()


def make_vec(
    env_factory: Callable[[], Any],
    n_envs: int = 4,
    asynchronous: bool = False,
) -> VectorEnv:
    """Create a vectorized environment with n_envs instances."""
    factories = [env_factory for _ in range(n_envs)]
    if asynchronous and n_envs > 1:
        return AsyncVectorEnv(factories)
    return SyncVectorEnv(factories)


__all__ = ["VectorEnv", "SyncVectorEnv", "AsyncVectorEnv", "make_vec"]
