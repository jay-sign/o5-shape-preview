"""Cognitive agents: memory-augmented deliberative agents with LLM policies and tool loops."""
from __future__ import annotations

import json
import os
import time
from typing import Any, Callable, Sequence
import urllib.error
import urllib.request

from .agents import AgenticPolicy, ToolSpec
from .communication import CommunicationBus, Message
from .core import AgentContext, Decision, json_safe
from .memory import EpisodicMemory, WorkingMemory


class GeminiPolicy:
    """Deliberative LLM policy powered by Google Gemini (with safe offline heuristic fallback)."""

    def __init__(
        self,
        persona: str = "A rational and adaptive agent.",
        model_name: str = "gemini-2.5-flash",
        api_key: str | None = None,
        allowed_actions: Sequence[Any] | None = None,
        temperature: float = 0.2,
        name: str = "gemini",
        max_calls: int = 200,
        mock_fallback: bool = True,
    ) -> None:
        self.persona = persona
        self.model_name = model_name
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY", "")
        self.allowed_actions = list(allowed_actions) if allowed_actions else None
        self.temperature = temperature
        self.name = name
        self.max_calls = max_calls
        self.mock_fallback = mock_fallback
        self.calls = 0

    def decide(self, observation: Any, context: AgentContext) -> Decision:
        if self.calls >= self.max_calls:
            raise RuntimeError(f"Gemini policy {self.name!r} exceeded call budget of {self.max_calls}")
        self.calls += 1

        prompt = self._build_prompt(observation, context)

        if self.api_key:
            try:
                response_text = self._call_gemini_api(prompt)
                parsed = self._parse_response(response_text)
                action = parsed.get("action", self.allowed_actions[0] if self.allowed_actions else 0)
                thought = parsed.get("thought", "")
                return Decision(action=action, details={"thought": thought, "policy": self.name, "live": True})
            except Exception as exc:
                if not self.mock_fallback:
                    raise RuntimeError(f"Gemini API request failed: {exc}") from exc

        # Offline heuristic fallback
        action = self._heuristic_decision(observation, context)
        return Decision(
            action=action,
            details={"policy": f"{self.name}_fallback", "thought": "Heuristic fallback decision executed."},
        )

    def _build_prompt(self, observation: Any, context: AgentContext) -> str:
        actions_str = f"Allowed actions: {json.dumps(self.allowed_actions)}" if self.allowed_actions else "Any valid action."
        return (
            f"Persona: {self.persona}\n"
            f"Agent ID: {context.agent_id}, Tick: {context.tick}\n"
            f"Observation: {json.dumps(json_safe(observation))}\n"
            f"{actions_str}\n"
            "Respond ONLY with a JSON object in the format: "
            '{"thought": "<your reasoning>", "action": <selected_action>}'
        )

    def _call_gemini_api(self, prompt: str) -> str:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model_name}:generateContent?key={self.api_key}"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": self.temperature,
                "responseMimeType": "application/json",
            },
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data["candidates"][0]["content"]["parts"][0]["text"]

    def _parse_response(self, text: str) -> dict[str, Any]:
        cleaned = text.strip()
        if cleaned.startswith("```json"):
            cleaned = cleaned[7:]
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
        return json.loads(cleaned.strip())

    def _heuristic_decision(self, observation: Any, context: AgentContext) -> Any:
        if self.allowed_actions:
            # Deterministic choice based on tick and agent_id
            idx = (hash(f"{context.agent_id}:{context.tick}") & 0xFFFF) % len(self.allowed_actions)
            return self.allowed_actions[idx]
        return 0


class CognitiveAgent:
    """High-level cognitive agent with working memory, episodic store, and communication."""

    def __init__(
        self,
        agent_id: str,
        policy: Any,
        persona: str = "Simulated entity",
        communication_bus: CommunicationBus | None = None,
        tools: Sequence[ToolSpec] = (),
        decision_interval: int = 1,
    ) -> None:
        self.id = agent_id
        self.policy = policy
        self.persona = persona
        self.bus = communication_bus
        self.working_memory = WorkingMemory()
        self.episodic_memory = EpisodicMemory()
        self.tools = {t.name: t for t in tools}
        self.decision_interval = decision_interval

        if self.bus:
            self.bus.register_agent(agent_id)

    def step(self, observation: Any, context: AgentContext) -> Decision:
        # 1. Perceive: Poll messages & record observation
        incoming = self.bus.poll_inbox(self.id) if self.bus else []
        for msg in incoming:
            self.episodic_memory.record(
                f"Received message from {msg.sender_id} via {msg.channel}: {msg.content}",
                importance=5.0,
                tags=("communication", msg.channel),
            )

        self.working_memory.add_observation(observation)
        self.episodic_memory.record(
            f"Observed state at tick {context.tick}: {json.dumps(json_safe(observation))[:120]}",
            importance=2.0,
            tags=("observation",),
        )

        # 2. Recall: Retrieve relevant past memories
        relevant_memories = self.episodic_memory.retrieve(top_k=3)
        memories_summary = [m.content for m in relevant_memories]

        augmented_obs = {
            "world_observation": observation,
            "relevant_memories": memories_summary,
            "incoming_messages": [m.to_dict() for m in incoming],
            "goal": self.working_memory.goal,
        }

        # 3. Deliberate
        decision = self.policy.decide(augmented_obs, context)

        # 4. Reflect if needed
        reflection = self.episodic_memory.reflect(threshold=15)
        if reflection:
            self.working_memory.update_scratchpad("latest_reflection", reflection)

        return decision


__all__ = ["CognitiveAgent", "GeminiPolicy"]
