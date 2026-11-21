"""Small, framework-neutral contracts shared by agentic and RL simulations."""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any, Mapping, Protocol, Sequence


def json_safe(value: Any) -> Any:
    """Convert common Python values to JSON-safe data and reject opaque objects."""
    if value is None or isinstance(value, (str, bool, int, float)):
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError("simulation evidence cannot contain NaN or infinite values")
        return value
    if isinstance(value, Mapping):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    if hasattr(value, "item"):
        return json_safe(value.item())
    if hasattr(value, "tolist"):
        return json_safe(value.tolist())
    raise TypeError(f"value of type {type(value).__name__} is not JSON serializable")


@dataclass(frozen=True)
class AgentContext:
    """Decision metadata supplied to a policy without exposing the environment."""

    agent_id: str
    seed: int
    tick: int
    elapsed_time: float = 0.0


@dataclass(frozen=True)
class Decision:
    """An action and optional audit details returned by a policy."""

    action: Any
    details: Mapping[str, Any] = field(default_factory=dict)


class Policy(Protocol):
    """A policy maps one observation to one action."""

    def decide(self, observation: Any, context: AgentContext) -> Decision:
        """Return an action for the observation."""


@dataclass(frozen=True)
class Agent:
    """An entity controlled by a policy.

    Args:
        id: Stable identifier used by the environment and result records.
        policy: Rule, LLM, or learned policy.
        decision_interval: Number of environment ticks between decisions.
        initial_action: Action held before a policy's first decision, if needed.
        metadata: JSON-safe labels for reports and grouping.
    """

    id: str
    policy: Policy
    decision_interval: int = 1
    initial_action: Any | None = None
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.id:
            raise ValueError("agent id must not be empty")
        if self.decision_interval < 1:
            raise ValueError("decision_interval must be at least 1")
        json_safe(self.metadata)
        if self.initial_action is not None:
            json_safe(self.initial_action)


@dataclass(frozen=True)
class StepResult:
    """One simultaneous multi-agent environment transition."""

    observations: Mapping[str, Any]
    rewards: Mapping[str, float]
    terminated: Mapping[str, bool]
    truncated: Mapping[str, bool]
    infos: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    events: Sequence[Mapping[str, Any]] = ()


class MultiAgentEnvironment(Protocol):
    """Environment contract consumed by :class:`Simulation`.

    ``step`` receives every live agent's action from the same pre-step state.
    Implementations resolve simultaneous actions and advance the world once.
    """

    def reset(self, *, seed: int) -> Mapping[str, Any]:
        """Reset and return observations keyed by agent id."""

    def step(self, actions: Mapping[str, Any]) -> StepResult:
        """Apply a simultaneous action set and return the next transition."""

    def close(self) -> None:
        """Release environment resources."""


@dataclass(frozen=True)
class EpisodeResult:
    """One single-agent RL transition."""

    observation: Any
    reward: float
    terminated: bool
    truncated: bool
    info: Mapping[str, Any] = field(default_factory=dict)


class SingleAgentEnvironment(Protocol):
    """Gymnasium-shaped API without a mandatory Gymnasium dependency."""

    def reset(self, *, seed: int) -> tuple[Any, Mapping[str, Any]]:
        """Start an episode and return its first observation and metadata."""

    def step(self, action: Any) -> EpisodeResult:
        """Advance one policy step."""

    def close(self) -> None:
        """Release resources."""

