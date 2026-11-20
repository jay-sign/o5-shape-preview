"""Reusable rule, callback-driven LLM, and learned-policy agents."""
from __future__ import annotations

from collections.abc import Callable, Sequence
import hashlib
import json
import random
import re
from typing import Any

from .core import AgentContext, Decision, json_safe


class RandomPolicy:
    """Seeded random baseline over a finite action list."""

    def __init__(self, actions: Sequence[Any], *, seed: int = 0) -> None:
        if not actions:
            raise ValueError("actions must contain at least one value")
        self.actions = tuple(json_safe(action) for action in actions)
        self._rng = random.Random(seed)

    def decide(self, observation: Any, context: AgentContext) -> Decision:
        del observation
        seed = f"{context.seed}:{context.agent_id}:{context.tick}"
        action = random.Random(seed).choice(self.actions)
        return Decision(action=action, details={"policy": "random", "seed": seed})

    def predict(self, observation: Any = None, deterministic: bool = True) -> Any:
        del observation, deterministic
        return self._rng.choice(self.actions)


class RulePolicy:
    """Wrap a deterministic Python decision rule as a policy."""

    def __init__(self, rule: Callable[[Any, AgentContext], Any], *, name: str = "rule") -> None:
        self.rule = rule
        self.name = name

    def decide(self, observation: Any, context: AgentContext) -> Decision:
        return Decision(action=self.rule(observation, context), details={"policy": self.name})


class LLMPolicy:
    """Bound an external model callback to a small, validated action vocabulary.

    The package does not bind a provider or grant simulated agents tool access.
    Pass a callable that accepts ``(observation, context)`` and returns an action
    or ``{"action": ..., "rationale": ...}``. The full callback output is kept
    in the episode decision log for audit/replay.
    """

    def __init__(
        self,
        decide: Callable[[Any, AgentContext], Any],
        *,
        allowed_actions: Sequence[Any],
        name: str = "llm",
        max_calls: int = 100,
    ) -> None:
        if not allowed_actions:
            raise ValueError("allowed_actions must contain at least one action")
        if max_calls < 1:
            raise ValueError("max_calls must be positive")
        self.callback = decide
        self.allowed_actions = tuple(json_safe(action) for action in allowed_actions)
        self.name = name
        self.max_calls = max_calls
        self.calls = 0

    def decide(self, observation: Any, context: AgentContext) -> Decision:
        if self.calls >= self.max_calls:
            raise RuntimeError(f"LLM policy {self.name!r} exceeded its {self.max_calls}-call budget")
        safe_observation = json_safe(observation)
        fingerprint = hashlib.sha256(
            json.dumps(safe_observation, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        self.calls += 1
        raw = self.callback(safe_observation, context)
        safe_raw = json_safe(raw)
        if isinstance(raw, dict) and "action" in raw:
            action = raw["action"]
        else:
            action = raw
        if action not in self.allowed_actions:
            raise ValueError(
                f"LLM policy {self.name!r} returned invalid action {action!r}; "
                f"allowed actions are {self.allowed_actions!r}"
            )
        return Decision(
            action=action,
            details={
                "policy": self.name,
                "observation_sha256": fingerprint,
                "callback_output": safe_raw,
                "call_number": self.calls,
            },
        )


class ToolSpec:
    """One explicitly granted Python tool available to an agentic callback.

    Tool functions receive a JSON-safe argument mapping. Keep tools scoped to
    the simulation and free of external side effects so all agents still choose
    from the same pre-step world state.
    """

    def __init__(
        self,
        name: str,
        description: str,
        function: Callable[[dict[str, Any]], Any],
        *,
        parameters: dict[str, Any] | None = None,
        validate_arguments: Callable[[dict[str, Any]], bool] | None = None,
    ) -> None:
        if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_.-]{0,63}", name):
            raise ValueError("tool name must start with a letter and contain only letters, digits, _, ., or -")
        if not isinstance(description, str) or not description:
            raise ValueError("tool description must not be empty")
        if not callable(function):
            raise TypeError("tool function must be callable")
        self.name = name
        self.description = description
        self.function = function
        self.parameters = json_safe(parameters or {"type": "object"})
        if not isinstance(self.parameters, dict) or self.parameters.get("type") != "object":
            raise ValueError("tool parameters must be a JSON Schema object with type='object'")
        self.validate_arguments = validate_arguments

    @property
    def schema(self) -> dict[str, Any]:
        """Small provider-neutral description for a model adapter."""
        return {"name": self.name, "description": self.description, "parameters": self.parameters}

    def invoke(self, arguments: Any) -> Any:
        if not isinstance(arguments, dict):
            raise ValueError(f"tool {self.name!r} arguments must be an object")
        safe_arguments = json_safe(arguments)
        if self.validate_arguments and not self.validate_arguments(safe_arguments):
            raise ValueError(f"tool {self.name!r} rejected its arguments")
        return json_safe(self.function(safe_arguments))


class AgenticPolicy:
    """Run a bounded model/tool loop and finish with one environment action.

    The callback receives ``(observation, context, tool_schemas, history)`` and
    returns either ``{"tool_call": {"name": ..., "arguments": {...}}}`` or
    ``{"action": ..., "rationale": ...}``. The callback is the provider
    integration point; only listed local tools can be invoked through this
    loop. Each turn and tool result is recorded in the decision trace.
    """

    def __init__(
        self,
        callback: Callable[[Any, AgentContext, Sequence[dict[str, Any]], Sequence[dict[str, Any]]], Any],
        *,
        tools: Sequence[ToolSpec],
        allowed_actions: Sequence[Any],
        name: str = "agentic",
        max_tool_calls: int = 4,
        max_model_calls: int = 500,
        max_tool_output_chars: int = 8192,
    ) -> None:
        if not callable(callback):
            raise TypeError("callback must be callable")
        if not allowed_actions:
            raise ValueError("allowed_actions must contain at least one action")
        if max_tool_calls < 0 or max_model_calls < 1 or max_tool_output_chars < 1:
            raise ValueError("tool calls must be non-negative and model/output limits must be positive")
        names = [tool.name for tool in tools]
        if len(names) != len(set(names)):
            raise ValueError("tool names must be unique")
        self.callback = callback
        self.tools = {tool.name: tool for tool in tools}
        self.allowed_actions = tuple(json_safe(action) for action in allowed_actions)
        self.name = name
        self.max_tool_calls = max_tool_calls
        self.max_model_calls = max_model_calls
        self.max_tool_output_chars = max_tool_output_chars
        self.model_calls = 0

    def decide(self, observation: Any, context: AgentContext) -> Decision:
        safe_observation = json_safe(observation)
        fingerprint = hashlib.sha256(
            json.dumps(safe_observation, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        schemas = [tool.schema for tool in self.tools.values()]
        history: list[dict[str, Any]] = []
        for _ in range(self.max_tool_calls + 1):
            if self.model_calls >= self.max_model_calls:
                raise RuntimeError(f"agentic policy {self.name!r} exceeded its {self.max_model_calls}-call budget")
            self.model_calls += 1
            raw = self.callback(safe_observation, context, schemas, tuple(history))
            safe_raw = json_safe(raw)
            if isinstance(raw, dict) and "tool_call" in raw:
                if len(history) >= self.max_tool_calls:
                    raise RuntimeError(f"agentic policy {self.name!r} exceeded its {self.max_tool_calls}-tool-call decision budget")
                request = raw["tool_call"]
                if not isinstance(request, dict) or set(request) != {"name", "arguments"}:
                    raise ValueError("tool_call must contain exactly 'name' and 'arguments'")
                tool_name = request["name"]
                if not isinstance(tool_name, str) or tool_name not in self.tools:
                    raise ValueError(f"agentic policy {self.name!r} requested ungranted tool {tool_name!r}")
                tool = self.tools[tool_name]
                arguments = json_safe(request["arguments"])
                result = tool.invoke(arguments)
                serialized = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
                if len(serialized) > self.max_tool_output_chars:
                    raise ValueError(f"tool {tool_name!r} output exceeded {self.max_tool_output_chars} characters")
                history.append({"tool": tool_name, "arguments": arguments, "result": result})
                continue

            action = raw.get("action") if isinstance(raw, dict) and "action" in raw else raw
            if action not in self.allowed_actions:
                raise ValueError(
                    f"agentic policy {self.name!r} returned invalid action {action!r}; "
                    f"allowed actions are {self.allowed_actions!r}"
                )
            return Decision(action=action, details={
                "policy": self.name,
                "observation_sha256": fingerprint,
                "model_call_count": self.model_calls,
                "tool_calls": history,
                "final_output": safe_raw,
            })
        raise RuntimeError("agentic tool loop ended without an action")


class LearnedPolicy:
    """Adapt a model exposing ``predict(observation)`` to the world-agent API."""

    def __init__(self, model: Any, *, name: str = "learned_policy", deterministic: bool = True) -> None:
        self.model = model
        self.name = name
        self.deterministic = deterministic

    def decide(self, observation: Any, context: AgentContext) -> Decision:
        if hasattr(self.model, "predict"):
            try:
                action = self.model.predict(observation, deterministic=self.deterministic)
            except TypeError:
                action = self.model.predict(observation)
        elif callable(self.model):
            action = self.model(observation)
        else:
            raise TypeError("learned model must be callable or expose predict(observation)")
        return Decision(action=json_safe(action), details={"policy": self.name})

