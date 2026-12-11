"""Base classes and execution context for modular o5 Shape workflows."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable


@dataclass
class WorkflowContext:
    """Execution context provided to all workflows."""

    project: Any  # project.Project
    experiment: Any | None = None  # project.Experiment | None
    reporter: Any | None = None  # JsonReporter | ConsoleReporter | None
    cancel_token: Any | None = None  # Flag, Event, or callable
    ask_user: Callable | None = None  # Interactive question callback
    guidance_drainer: Callable | None = None  # In-flight steering drainer
    guidance_peek: Callable | None = None  # Non-destructive check for queued steering
    compute_policy: str | None = None  # 'device' | 'ask' | 'cloud'
    compute_config_dir: Path | None = None  # AppData dir holding compute_config.json
    model: str | None = None  # Optional model override from server/caller
    client_type: str | None = None  # Optional provider override ('ANTIGRAVITY' | 'CODEX' | 'GEMINI-WEB')
    codex_reasoning_effort: str | None = None  # Optional Codex effort ('low' | 'medium' | 'high' | 'xhigh')
    ai_config_dir: Path | None = None  # AppData dir holding ai_config.json (defaults to compute_config_dir)
    extra: dict[str, Any] = field(default_factory=dict)

    def is_cancelled(self) -> bool:
        """Check if execution has been cancelled."""
        if self.cancel_token is None:
            return False
        if callable(self.cancel_token):
            return bool(self.cancel_token())
        if hasattr(self.cancel_token, "is_set"):
            return self.cancel_token.is_set()
        return bool(self.cancel_token)

    def drain_guidance(self) -> list[dict]:
        """Drain any pending user guidance messages."""
        if self.guidance_drainer and callable(self.guidance_drainer):
            return self.guidance_drainer()
        return []

    def has_guidance(self) -> bool:
        """Return True when steering guidance is waiting without consuming it."""
        if self.guidance_peek and callable(self.guidance_peek):
            return bool(self.guidance_peek())
        return False


class BaseWorkflow(ABC):
    """Abstract base class for all o5 Shape workflows."""

    @property
    @abstractmethod
    def id(self) -> str:
        """Unique identifier (e.g. 'experiment_simulation')."""
        pass

    @property
    @abstractmethod
    def tool_name(self) -> str:
        """Function name exposed to the Main Chat Agent (e.g. 'run_experiment')."""
        pass

    @property
    @abstractmethod
    def title(self) -> str:
        """Human-readable title (e.g. 'Run Physics Experiment')."""
        pass

    @property
    @abstractmethod
    def description(self) -> str:
        """Detailed description used in LLM tool selection."""
        pass

    kit: str = ""
    """Name of the kit this workflow's own agent works from; empty for workflows that are not kit-based."""

    routing: str = ""
    """One line telling the main agent when to choose this workflow (feeds the generated routing guide)."""

    @property
    def kind(self) -> str:
        """Category kind (e.g. 'experiment', 'world')."""
        return "workflow"

    @abstractmethod
    def run(self, ctx: WorkflowContext, **kwargs) -> dict[str, Any]:
        """Execute the workflow synchronously within the provided context."""
        pass

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        """Return the typed, callable tool function exposed to the agent.

        Subclasses can override this to provide specific parameter signatures,
        rich type hints, and parameter docstrings for the LLM.
        """
        wf_self = self

        def dynamic_workflow_tool(**kwargs) -> str:
            import json
            res = wf_self.run(ctx, **kwargs)
            return json.dumps(res, indent=2)

        dynamic_workflow_tool.__name__ = self.tool_name
        dynamic_workflow_tool.__doc__ = f"{self.description}\n\nTitle: {self.title}"
        return dynamic_workflow_tool


def make_ask_user_tool(ask_fn_or_getter: Callable) -> Callable:
    """Wrap an interactive ask callback into a schema-clean ``ask_user`` agent tool."""

    def ask_user(question: str, options: list[str], default: str = "") -> str:
        """Ask the user one short question with 2-4 concrete options and wait for the answer.

        Use this instead of asking in plain chat whenever you need a decision that changes what
        you plan or build. The user can also type their own answer.

        Args:
            question: One short, specific question.
            options: 2-4 short option labels, best option first.
            default: Option used if the user does not answer in time (defaults to the first option).
        """
        opts = [str(o).strip() for o in (options or []) if str(o).strip()][:4]
        if len(opts) < 2:
            return (
                "No interactive choice needed (fewer than 2 options given). "
                "Pick the most reasonable option yourself, record it, and continue."
            )
        cb = ask_fn_or_getter() if getattr(ask_fn_or_getter, "_is_getter", False) else ask_fn_or_getter
        if cb is None:
            return (
                "No interactive channel is available. Pick the most reasonable option yourself, "
                "record it in Assumptions, and continue."
            )
        answer = cb(question, options=opts, default=default or opts[0])
        return f"The user answered: {answer}"

    return ask_user


