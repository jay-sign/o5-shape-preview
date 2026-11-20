"""Run deterministic, mixed-policy, simultaneous multi-agent episodes."""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Callable, Mapping, Sequence

from .core import Agent, AgentContext, MultiAgentEnvironment, json_safe
from .results import SimulationBatch, SimulationResult


@dataclass
class Simulation:
    """A small Python-first runner for rule, LLM, and learned world agents."""

    name: str
    environment: MultiAgentEnvironment | Callable[[], MultiAgentEnvironment]
    agents: Sequence[Agent]
    metadata: Mapping[str, Any] | None = None

    def __post_init__(self) -> None:
        ids = [agent.id for agent in self.agents]
        if not ids:
            raise ValueError("a simulation needs at least one agent")
        if len(ids) != len(set(ids)):
            raise ValueError("agent ids must be unique")
        json_safe(self.metadata or {})
        if not callable(self.environment) and not hasattr(self.environment, "reset"):
            raise TypeError("environment must implement reset/step/close or be a factory that returns one")

    def _new_environment(self) -> tuple[MultiAgentEnvironment, bool]:
        if callable(self.environment) and not hasattr(self.environment, "reset"):
            environment = self.environment()
            label = "environment factory"
        else:
            environment = self.environment
            label = "environment"
        missing = [name for name in ("reset", "step", "close") if not callable(getattr(environment, name, None))]
        if missing:
            raise TypeError(f"{label} must provide callable reset, step, and close methods; missing {missing}")
        return environment, True

    def run_many(self, *, seeds: Sequence[int], max_steps: int = 500) -> SimulationBatch:
        """Run independent seeded replications; pass an environment factory."""
        if not callable(self.environment) or hasattr(self.environment, "reset"):
            raise ValueError("run_many requires environment=lambda: fresh_environment()")
        if not seeds:
            raise ValueError("seeds must contain at least one seed")
        return SimulationBatch(tuple(self.run(seed=int(seed), max_steps=max_steps) for seed in seeds))

    def run(self, *, seed: int = 0, max_steps: int = 500) -> SimulationResult:
        """Run one episode and return its complete decision and state trace.

        Every live policy observes the same state before the environment applies
        any actions. ``decision_interval`` lets a high-level policy make a choice
        every N ticks while its last action remains active between decisions.
        """
        if max_steps < 1:
            raise ValueError("max_steps must be positive")
        environment, close_environment = self._new_environment()
        agent_by_id = {agent.id: agent for agent in self.agents}

        try:
            observations = dict(environment.reset(seed=seed))
            unknown = set(observations) - set(agent_by_id)
            if unknown:
                raise ValueError(f"environment returned observations for unknown agents: {sorted(unknown)}")

            live = set(observations)
            totals = {agent_id: 0.0 for agent_id in agent_by_id}
            held_actions = {agent.id: agent.initial_action for agent in self.agents}
            decisions: list[dict[str, Any]] = []
            trace: list[dict[str, Any]] = []
            events: list[dict[str, Any]] = []
            status = "completed" if not live else "time_limit"
            steps = 0
            for tick in range(max_steps):
                if not live:
                    break
                actions: dict[str, Any] = {}
                for agent_id in sorted(live):
                    agent = agent_by_id[agent_id]
                    if tick % agent.decision_interval == 0 or held_actions[agent_id] is None:
                        context = AgentContext(agent_id=agent_id, seed=seed, tick=tick)
                        decision = agent.policy.decide(observations[agent_id], context)
                        safe_action = json_safe(decision.action)
                        held_actions[agent_id] = safe_action
                        decisions.append({
                            "tick": tick,
                            "agent_id": agent_id,
                            "action": safe_action,
                            "details": json_safe(decision.details),
                        })
                    actions[agent_id] = held_actions[agent_id]

                transition = environment.step(actions)
                next_observations = dict(transition.observations)
                for agent_id, reward in transition.rewards.items():
                    if agent_id not in totals:
                        raise ValueError(f"environment returned reward for unknown agent {agent_id!r}")
                    if not math.isfinite(float(reward)):
                        raise ValueError(f"environment returned a non-finite reward for {agent_id!r}")
                    totals[agent_id] += float(reward)
                events.extend(json_safe(event) for event in transition.events)
                trace.append(json_safe({
                    "tick": tick,
                    "observations": observations,
                    "actions": actions,
                    "rewards": transition.rewards,
                    "next_observations": next_observations,
                    "infos": transition.infos,
                    "events": transition.events,
                }))
                steps = tick + 1

                for agent_id in tuple(live):
                    if transition.terminated.get(agent_id, False) or transition.truncated.get(agent_id, False):
                        live.remove(agent_id)
                observations = next_observations
                if not live:
                    status = "truncated" if any(transition.truncated.values()) else "completed"
                    break
                missing = live - set(observations)
                if missing:
                    raise ValueError(f"environment omitted observations for live agents: {sorted(missing)}")
        finally:
            if close_environment:
                environment.close()

        return SimulationResult(
            name=self.name,
            seed=seed,
            status=status,
            ticks=steps,
            returns=totals,
            decisions=decisions,
            trace=trace,
            events=events,
            metadata={"agents": [agent.id for agent in self.agents], **dict(self.metadata or {})},
        )

