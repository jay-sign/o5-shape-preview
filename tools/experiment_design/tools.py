"""Tools that keep one experiment plan valid before execution begins."""
from __future__ import annotations

from pathlib import Path

from ai import ToolCollection
from tools.tool_scope import tool_scope
from .validator import validate_plan_file

experiment_design_tools = ToolCollection()


@experiment_design_tools
def validate_experiment_design(plan_path: str | None = None) -> dict:
    """Validate an experiment.md contract.

    Call after writing or revising the plan and fix every reported issue
    before handing the plan to a Worker. Returns valid=true only when the
    plan satisfies the required headings, YAML blocks, references, seeds,
    budget, and deliverables rules.

    Args:
        plan_path: Optional path to the experiment plan. If omitted, validates
            the plan for the currently active experiment.
    """
    if plan_path:
        try:
            target = tool_scope.resolve(plan_path)
        except ValueError as exc:
            return {"valid": False, "path": plan_path, "diagnostics": [str(exc)]}
    else:
        target = tool_scope.active_plan_path

    try:
        relative_path = target.relative_to(tool_scope.root)
    except ValueError:
        relative_path = target

    if not target.is_file():
        return {
            "valid": False,
            "path": str(relative_path),
            "diagnostics": [f"{target.name} has not been written yet."],
        }

    is_valid, diagnostics = validate_plan_file(str(target))
    return {
        "valid": is_valid,
        "path": str(relative_path),
        "diagnostics": diagnostics,
    }


__all__ = ["experiment_design_tools", "validate_experiment_design"]
