"""Cognitive memory architectures: working memory, episodic storage, and reflection."""
from __future__ import annotations

from dataclasses import dataclass, field
import math
import time
from typing import Any, Sequence

from .core import json_safe


@dataclass
class MemoryItem:
    """One record stored in agent memory."""

    content: str
    importance: float = 1.0  # 1.0 (trivial) to 10.0 (critical)
    timestamp: float = field(default_factory=time.time)
    tags: tuple[str, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "content": self.content,
            "importance": self.importance,
            "timestamp": self.timestamp,
            "tags": list(self.tags),
            "metadata": json_safe(self.metadata),
        }


class WorkingMemory:
    """Short-term working memory containing immediate context, active goal, and scratchpad."""

    def __init__(self, capacity: int = 10) -> None:
        self.capacity = capacity
        self.goal: str = ""
        self.scratchpad: dict[str, Any] = {}
        self.recent_observations: list[Any] = []

    def set_goal(self, goal: str) -> None:
        self.goal = str(goal)

    def update_scratchpad(self, key: str, value: Any) -> None:
        self.scratchpad[key] = json_safe(value)

    def add_observation(self, obs: Any) -> None:
        self.recent_observations.append(json_safe(obs))
        if len(self.recent_observations) > self.capacity:
            self.recent_observations.pop(0)

    def summary(self) -> dict[str, Any]:
        return {
            "goal": self.goal,
            "scratchpad": dict(self.scratchpad),
            "recent_observations_count": len(self.recent_observations),
        }


class EpisodicMemory:
    """Episodic memory store with recency decay and importance ranking."""

    def __init__(self, decay_rate: float = 0.005, capacity: int = 500) -> None:
        self.decay_rate = decay_rate
        self.capacity = capacity
        self.memories: list[MemoryItem] = []

    def record(self, content: str, importance: float = 1.0, tags: Sequence[str] = (), **metadata: Any) -> MemoryItem:
        item = MemoryItem(
            content=content,
            importance=max(0.1, min(10.0, float(importance))),
            timestamp=time.time(),
            tags=tuple(tags),
            metadata=dict(metadata),
        )
        self.memories.append(item)
        if len(self.memories) > self.capacity:
            # Evict lowest-scoring item
            now = time.time()
            scores = [m.importance * math.exp(-self.decay_rate * (now - m.timestamp)) for m in self.memories]
            worst_idx = int(scores.index(min(scores)))
            self.memories.pop(worst_idx)
        return item

    def retrieve(
        self,
        query: str | None = None,
        top_k: int = 5,
        tag: str | None = None,
    ) -> list[MemoryItem]:
        """Retrieve top-k memories scored by relevance, recency, and importance."""
        if not self.memories:
            return []

        now = time.time()
        scored: list[tuple[float, MemoryItem]] = []

        query_tokens = set(query.lower().split()) if query else set()

        for m in self.memories:
            if tag and tag not in m.tags:
                continue

            # Recency factor in [0, 1]
            recency = math.exp(-self.decay_rate * (now - m.timestamp))

            # Importance factor
            importance = m.importance / 10.0

            # Relevance match
            if query_tokens:
                content_tokens = set(m.content.lower().split())
                overlap = len(query_tokens.intersection(content_tokens)) / max(1, len(query_tokens))
            else:
                overlap = 1.0

            total_score = 0.5 * overlap + 0.3 * recency + 0.2 * importance
            scored.append((total_score, m))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [item for _, item in scored[:top_k]]

    def reflect(self, threshold: int = 15) -> str | None:
        """Synthesize high-level insights when memory density exceeds threshold."""
        if len(self.memories) < threshold:
            return None
        recent = self.memories[-threshold:]
        # Extract themes
        themes = {}
        for m in recent:
            for t in m.tags:
                themes[t] = themes.get(t, 0) + 1
        top_themes = sorted(themes.items(), key=lambda x: x[1], reverse=True)[:3]
        theme_str = ", ".join(f"{k} ({v}x)" for k, v in top_themes) if top_themes else "general activities"
        reflection = f"Reflection over last {threshold} events: Primary focuses were {theme_str}."
        self.record(reflection, importance=8.0, tags=("reflection",))
        return reflection


__all__ = ["EpisodicMemory", "MemoryItem", "WorkingMemory"]
