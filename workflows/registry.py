"""Workflow registry mapping workflows to their execution instances and tool metadata."""

from __future__ import annotations

from typing import Any
from .base import BaseWorkflow
from .world_generation import WorldGenerationWorkflow
from .experiment_simulation import ExperimentSimulationWorkflow
from .experiment_resume import ExperimentResumeWorkflow


class WorkflowRegistry:
    """Registry of invokable workflows."""

    def __init__(self, workflows: tuple[BaseWorkflow, ...] = ()) -> None:
        self._workflows: dict[str, BaseWorkflow] = {}
        for workflow in workflows:
            self.register(workflow)

    def register(self, workflow: BaseWorkflow) -> None:
        if workflow.id in self._workflows:
            raise ValueError(f"Workflow is already registered: {workflow.id}")
        self._workflows[workflow.id] = workflow

    def get(self, workflow_id: str) -> BaseWorkflow | None:
        return self._workflows.get(workflow_id)

    def get_by_tool_name(self, tool_name: str) -> BaseWorkflow | None:
        for wf in self._workflows.values():
            if wf.tool_name == tool_name:
                return wf
        return None

    def all(self) -> tuple[BaseWorkflow, ...]:
        return tuple(self._workflows.values())


def default_registry() -> WorkflowRegistry:
    """Return the default registry with the 3 primary workflows."""
    return WorkflowRegistry((
        WorldGenerationWorkflow(),
        ExperimentSimulationWorkflow(),
        ExperimentResumeWorkflow(),
    ))


__all__ = ["WorkflowRegistry", "default_registry"]
