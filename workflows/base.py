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
    compute_policy: str | None = None  # 'device' | 'ask' | 'cloud'
    compute_config_dir: Path | None = None  # AppData dir holding compute_config.json
    model: str | None = None  # Optional model override from server/caller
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

