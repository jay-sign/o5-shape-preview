"""Lazy adapter from the local simultaneous-action contract to PettingZoo Parallel."""
from __future__ import annotations

from typing import Any, Callable, Mapping, Sequence


def to_pettingzoo_parallel(
    environment_factory: Callable[[], Any],
    *,
    possible_agents: Sequence[str],
    observation_spaces: Mapping[str, Any] | Any,
    action_spaces: Mapping[str, Any] | Any,
):
    """Create a PettingZoo ParallelEnv wrapper for a local multi-agent environment.

    All agents choose actions against the same pre-step state. Different spaces
    per agent are supported. PettingZoo and its training framework remain
    optional dependencies; call this only when you need that integration.
    """
    try:
        from pettingzoo import ParallelEnv
    except ModuleNotFoundError as exc:
        raise RuntimeError("install PettingZoo with `pip install -e '.[multiagent]'` to create this adapter") from exc

    agent_ids = list(possible_agents)
    if not agent_ids or len(agent_ids) != len(set(agent_ids)):
        raise ValueError("possible_agents must be a non-empty sequence of unique ids")

    def for_agent(spaces, agent):
        return spaces[agent] if isinstance(spaces, Mapping) else spaces

    class AdaptedParallelEnvironment(ParallelEnv):
        metadata = {"render_modes": [], "name": "o5_shape_parallel_adapter"}

        def __init__(self) -> None:
            self.possible_agents = list(agent_ids)
            self.agents: list[str] = []
            self.environment = None

        def observation_space(self, agent):
            return for_agent(observation_spaces, agent)

        def action_space(self, agent):
            return for_agent(action_spaces, agent)

        def reset(self, seed: int | None = None, options: dict | None = None):
            del options
            if self.environment is not None:
                self.environment.close()
            self.environment = environment_factory()
            observations = dict(self.environment.reset(seed=0 if seed is None else seed))
            unknown = set(observations) - set(self.possible_agents)
            if unknown:
                raise ValueError(f"local environment returned unknown agents: {sorted(unknown)}")
            self.agents = list(observations)
            return observations, {agent: {} for agent in observations}

        def step(self, actions):
            if self.environment is None:
                raise RuntimeError("call reset() before step()")
            if set(actions) != set(self.agents):
                raise ValueError("actions must contain exactly the currently active agents")
            transition = self.environment.step(actions)
            terminations = {agent: bool(transition.terminated.get(agent, False)) for agent in self.agents}
            truncations = {agent: bool(transition.truncated.get(agent, False)) for agent in self.agents}
            rewards = {agent: float(transition.rewards.get(agent, 0.0)) for agent in self.agents}
            infos = {agent: dict(transition.infos.get(agent, {})) for agent in self.agents}
            self.agents = [agent for agent in self.agents if not terminations[agent] and not truncations[agent]]
            if not self.agents:
                self.environment.close()
                self.environment = None
            return dict(transition.observations), rewards, terminations, truncations, infos

        def close(self) -> None:
            if self.environment is not None:
                self.environment.close()
                self.environment = None
            self.agents = []

    return AdaptedParallelEnvironment()

