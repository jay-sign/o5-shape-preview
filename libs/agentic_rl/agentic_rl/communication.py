"""Multi-agent communication bus: spatial broadcasts, direct whispers, and public channels."""
from __future__ import annotations

from dataclasses import dataclass, field
import math
import time
from typing import Any, Sequence

from .core import json_safe


@dataclass
class Message:
    """One transmitted communication packet."""

    sender_id: str
    recipient_id: str | None  # None for broadcast or public channel
    channel: str  # "direct", "spatial", "public"
    content: Any
    timestamp: float = field(default_factory=time.time)
    location: tuple[float, float] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "sender_id": self.sender_id,
            "recipient_id": self.recipient_id,
            "channel": self.channel,
            "content": json_safe(self.content),
            "timestamp": self.timestamp,
            "location": list(self.location) if self.location else None,
            "metadata": json_safe(self.metadata),
        }


class CommunicationBus:
    """Shared message routing bus for multi-agent simulations."""

    def __init__(self) -> None:
        self._inboxes: dict[str, list[Message]] = {}
        self._public_log: list[Message] = []
        self._agent_positions: dict[str, tuple[float, float]] = {}

    def register_agent(self, agent_id: str, initial_position: tuple[float, float] | None = None) -> None:
        if agent_id not in self._inboxes:
            self._inboxes[agent_id] = []
        if initial_position is not None:
            self._agent_positions[agent_id] = initial_position

    def update_position(self, agent_id: str, position: tuple[float, float]) -> None:
        self._agent_positions[agent_id] = (float(position[0]), float(position[1]))

    def send_direct(self, sender_id: str, recipient_id: str, content: Any, **metadata: Any) -> Message:
        """Send a private direct message to a specific agent."""
        msg = Message(
            sender_id=sender_id,
            recipient_id=recipient_id,
            channel="direct",
            content=json_safe(content),
            metadata=dict(metadata),
        )
        if recipient_id in self._inboxes:
            self._inboxes[recipient_id].append(msg)
        return msg

    def broadcast_spatial(
        self,
        sender_id: str,
        radius: float,
        content: Any,
        origin: tuple[float, float] | None = None,
        **metadata: Any,
    ) -> list[Message]:
        """Broadcast a message to all agents within Euclidean distance radius."""
        sender_pos = origin or self._agent_positions.get(sender_id, (0.0, 0.0))
        delivered = []

        for target_id, target_pos in self._agent_positions.items():
            if target_id == sender_id:
                continue
            dist = math.dist(sender_pos, target_pos)
            if dist <= radius:
                msg = Message(
                    sender_id=sender_id,
                    recipient_id=target_id,
                    channel="spatial",
                    content=json_safe(content),
                    location=sender_pos,
                    metadata={"distance": dist, **metadata},
                )
                if target_id in self._inboxes:
                    self._inboxes[target_id].append(msg)
                delivered.append(msg)
        return delivered

    def post_public(self, sender_id: str, topic: str, content: Any, **metadata: Any) -> Message:
        """Post a message to the public broadcast channel readable by all."""
        msg = Message(
            sender_id=sender_id,
            recipient_id=None,
            channel="public",
            content=json_safe(content),
            metadata={"topic": topic, **metadata},
        )
        self._public_log.append(msg)
        for inbox in self._inboxes.values():
            inbox.append(msg)
        return msg

    def poll_inbox(self, agent_id: str, clear: bool = True) -> list[Message]:
        """Retrieve incoming messages for an agent."""
        if agent_id not in self._inboxes:
            return []
        messages = list(self._inboxes[agent_id])
        if clear:
            self._inboxes[agent_id].clear()
        return messages


__all__ = ["CommunicationBus", "Message"]
