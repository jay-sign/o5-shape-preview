"""Grid environments for multi-agent behavior and tabular reinforcement learning."""
from __future__ import annotations

from dataclasses import dataclass
import random
from typing import Any, Mapping

from ..core import EpisodeResult, StepResult

Action = str
MOVES: dict[str, tuple[int, int]] = {
    "up": (-1, 0),
    "right": (0, 1),
    "down": (1, 0),
    "left": (0, -1),
    "wait": (0, 0),
}


class GridEvacuation:
    """A simultaneous-action evacuation scenario for mixed agent populations.

    Agents share a small map, see one another's positions, and move toward an
    exit. Conflicting moves are resolved from a seeded priority order. Moving
    into a cell occupied at the start of a tick is disallowed, so there are no
    hidden order effects from sequential updates.
    """

    def __init__(
        self,
        *,
        width: int,
        height: int,
        starts: Mapping[str, tuple[int, int]],
        exit: tuple[int, int],
        walls: set[tuple[int, int]] | None = None,
        step_cost: float = -0.01,
        evacuation_reward: float = 1.0,
    ) -> None:
        if width < 2 or height < 2:
            raise ValueError("grid width and height must each be at least 2")
        if not starts:
            raise ValueError("starts must include at least one agent")
        if len(starts) != len(set(starts)):
            raise ValueError("agent ids must be unique")
        self.width, self.height = width, height
        self.starts = {name: tuple(pos) for name, pos in starts.items()}
        self.exit = tuple(exit)
        self.walls = set(walls or set())
        self.step_cost = float(step_cost)
        self.evacuation_reward = float(evacuation_reward)
        self._validate_cell(self.exit, "exit")
        for name, position in self.starts.items():
            self._validate_cell(position, f"start for {name}")
        if self.exit in self.walls or any(position in self.walls for position in self.starts.values()):
            raise ValueError("the exit and agent starts must be walkable cells")
        if len(set(self.starts.values())) != len(self.starts):
            raise ValueError("agents cannot start in the same cell")
        self._positions = dict(self.starts)
        self._evacuated: set[str] = set()
        self._seed = 0
        self._tick = 0

    def _validate_cell(self, cell: tuple[int, int], label: str) -> None:
        row, col = cell
        if not (0 <= row < self.height and 0 <= col < self.width):
            raise ValueError(f"{label} {cell!r} is outside the grid")

    def _observation(self, agent_id: str) -> dict[str, Any]:
        row, col = self._positions[agent_id]
        return {
            "agent_id": agent_id,
            "position": [row, col],
            "exit": list(self.exit),
            "grid_size": [self.height, self.width],
            "walls": [list(cell) for cell in sorted(self.walls)],
            "other_agents": [
                {"id": other_id, "position": list(position), "evacuated": other_id in self._evacuated}
                for other_id, position in sorted(self._positions.items())
                if other_id != agent_id
            ],
        }

    def reset(self, *, seed: int) -> dict[str, dict[str, Any]]:
        self._seed = int(seed)
        self._tick = 0
        self._positions = dict(self.starts)
        self._evacuated = {name for name, position in self._positions.items() if position == self.exit}
        return {name: self._observation(name) for name in self.starts if name not in self._evacuated}

    def step(self, actions: Mapping[str, Action]) -> StepResult:
        live = set(self.starts) - self._evacuated
        if set(actions) != live:
            raise ValueError(f"actions must cover the live agents exactly; expected {sorted(live)}")
        for agent_id, action in actions.items():
            if action not in MOVES:
                raise ValueError(f"agent {agent_id!r} chose invalid action {action!r}; choose from {tuple(MOVES)}")

        occupied = {position: name for name, position in self._positions.items() if name not in self._evacuated}
        proposed: dict[str, tuple[int, int]] = {}
        for agent_id in live:
            row, col = self._positions[agent_id]
            dr, dc = MOVES[actions[agent_id]]
            target = row + dr, col + dc
            if not (0 <= target[0] < self.height and 0 <= target[1] < self.width):
                target = row, col
            elif target in self.walls or (target in occupied and occupied[target] != agent_id):
                target = row, col
            proposed[agent_id] = target

        priorities = list(live)
        random.Random(self._seed + self._tick).shuffle(priorities)
        priority_rank = {agent_id: rank for rank, agent_id in enumerate(priorities)}
        by_target: dict[tuple[int, int], list[str]] = {}
        for agent_id, target in proposed.items():
            by_target.setdefault(target, []).append(agent_id)
        accepted: dict[str, tuple[int, int]] = {}
        events: list[dict[str, Any]] = []
        for target, contenders in by_target.items():
            contenders.sort(key=priority_rank.__getitem__)
            winner = contenders[0]
            accepted[winner] = target
            for loser in contenders[1:]:
                accepted[loser] = self._positions[loser]
                events.append({"type": "movement_conflict", "winner": winner, "agent_id": loser, "cell": list(target)})

        self._positions.update(accepted)
        rewards = {agent_id: self.step_cost if agent_id in live else 0.0 for agent_id in self.starts}
        terminated = {agent_id: agent_id in self._evacuated for agent_id in self.starts}
        truncated = {agent_id: False for agent_id in self.starts}
        for agent_id in live:
            if self._positions[agent_id] == self.exit:
                self._evacuated.add(agent_id)
                terminated[agent_id] = True
                rewards[agent_id] += self.evacuation_reward
                events.append({"type": "evacuated", "agent_id": agent_id, "tick": self._tick})
        self._tick += 1
        observations = {name: self._observation(name) for name in self.starts if name not in self._evacuated}
        return StepResult(
            observations=observations,
            rewards=rewards,
            terminated=terminated,
            truncated=truncated,
            infos={name: {"position": list(pos), "evacuated": name in self._evacuated} for name, pos in self._positions.items()},
            events=events,
        )

    def close(self) -> None:
        """The reference grid has no external resources to release."""


@dataclass
class GridNavigation:
    """A compact discrete control task with a Gymnasium-shaped step contract."""

    size: int = 6
    start: tuple[int, int] = (0, 0)
    goal: tuple[int, int] = (5, 5)
    walls: set[tuple[int, int]] | None = None
    max_steps: int = 100

    actions = ("up", "right", "down", "left")

    def __post_init__(self) -> None:
        if self.size < 2:
            raise ValueError("size must be at least 2")
        self.walls = set(self.walls or set())
        for label, (row, col) in (("start", self.start), ("goal", self.goal)):
            if not (0 <= row < self.size and 0 <= col < self.size):
                raise ValueError(f"{label} is outside the grid")
        if self.start in self.walls or self.goal in self.walls:
            raise ValueError("start and goal must not be walls")
        if self.max_steps < 1:
            raise ValueError("max_steps must be positive")
        self.position = self.start
        self.steps = 0

    @property
    def n_states(self) -> int:
        return self.size * self.size

    @property
    def n_actions(self) -> int:
        return len(self.actions)

    def encode(self, position: tuple[int, int]) -> int:
        return position[0] * self.size + position[1]

    def reset(self, *, seed: int) -> tuple[int, dict[str, Any]]:
        del seed  # This reference task has no stochastic reset state.
        self.position = self.start
        self.steps = 0
        return self.encode(self.position), {"position": list(self.position)}

    def step(self, action: int) -> EpisodeResult:
        if not isinstance(action, int) or isinstance(action, bool) or not 0 <= action < self.n_actions:
            raise ValueError(f"action must be an integer from 0 to {self.n_actions - 1}")
        row, col = self.position
        dr, dc = MOVES[self.actions[action]]
        target = row + dr, col + dc
        if not (0 <= target[0] < self.size and 0 <= target[1] < self.size) or target in self.walls:
            target = self.position
            reward = -0.05
        else:
            reward = -0.01
        self.position = target
        self.steps += 1
        terminated = self.position == self.goal
        truncated = self.steps >= self.max_steps and not terminated
        if terminated:
            reward += 1.0
        return EpisodeResult(
            observation=self.encode(self.position),
            reward=reward,
            terminated=terminated,
            truncated=truncated,
            info={"position": list(self.position), "success": terminated, "steps": self.steps},
        )

    def close(self) -> None:
        """The reference grid has no external resources to release."""

