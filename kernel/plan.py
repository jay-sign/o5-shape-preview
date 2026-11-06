"""The machine-readable portion of an ``experiment.md`` contract.

``experiment.md`` remains the human source of truth.  This module only reads
the named YAML blocks that the execution layer needs: modes, evaluator
components, budget, seeds, answer rule, and optional objectives.  It does not
try to turn the Designer's scientific judgement into a rigid schema.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal


class PlanError(ValueError):
    """Raised when a plan cannot be read as an executable experiment contract."""


@dataclass(frozen=True)
class Objective:
    """One metric used to select or rank an answer."""

    metric: str
    goal: Literal["minimize", "maximize"]
    required: bool = False


@dataclass(frozen=True)
class ExecutionBudget:
    """Limits that the executor can enforce without interpreting experiment logic."""

    max_runs: int | None = None
    max_wall_clock_min: float | None = None
    max_revision_rounds: int | None = None


@dataclass(frozen=True)
class ExperimentPlan:
    """A light representation of the executable parts of one experiment plan."""

    path: Path
    modes: tuple[str, ...] = ()
    components: tuple[dict[str, Any], ...] = ()
    answer_rule: dict[str, Any] = field(default_factory=dict)
    objectives: tuple[Objective, ...] = ()
    budget: ExecutionBudget = field(default_factory=ExecutionBudget)
    seeds: dict[str, Any] = field(default_factory=dict)
    deliverables: tuple[dict[str, Any], ...] = ()
    blocks: dict[str, Any] = field(default_factory=dict, repr=False)

    @property
    def backend(self) -> str | None:
        """The single native evaluator backend, when the plan declares one."""
        native = [
            str(component.get("kind"))
            for component in self.components
            if component.get("fidelity", "native") == "native" and component.get("kind")
        ]
        return native[0] if len(native) == 1 else None

    @property
    def max_runs(self) -> int | None:
        return self.budget.max_runs


def _yaml_blocks(text: str) -> dict[str, Any]:
    """Read named YAML fences, matching the format used by experiment.md."""
    import re
    try:
        import yaml
    except ModuleNotFoundError as exc:
        raise PlanError("reading experiment.md requires the optional PyYAML dependency") from exc

    blocks: dict[str, Any] = {}
    pattern = re.compile(r"```ya?ml(?::|\s+)?(\w+)?\r?\n(.*?)```", re.DOTALL | re.IGNORECASE)
    for match in pattern.finditer(text):
        name, body = match.group(1), match.group(2)
        try:
            value = yaml.safe_load(body)
        except yaml.YAMLError as exc:
            label = name or "unnamed"
            raise PlanError(f"invalid YAML in the {label!r} plan block: {exc}") from exc
        if name:
            blocks[name.lower()] = value
        elif isinstance(value, dict):
            blocks.update({str(key).lower(): item for key, item in value.items()})
    return blocks


def _positive_int(value: Any, label: str) -> int | None:
    if value is None:
        return None
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise PlanError(f"budget.{label} must be a positive integer")
    return value


def _positive_number(value: Any, label: str) -> float | None:
    if value is None:
        return None
    if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
        raise PlanError(f"budget.{label} must be a positive number")
    return float(value)


def _nonnegative_int(value: Any, label: str) -> int | None:
    if value is None:
        return None
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise PlanError(f"budget.{label} must be a non-negative integer")
    return value


def _objectives(answer_rule: dict[str, Any]) -> tuple[Objective, ...]:
    raw = answer_rule.get("objectives")
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise PlanError("answer_rule.objectives must be a list")

    objectives: list[Objective] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise PlanError(f"answer_rule.objectives[{index}] must be a mapping")
        metric, goal = item.get("metric"), item.get("goal")
        if not isinstance(metric, str) or not metric.strip():
            raise PlanError(f"answer_rule.objectives[{index}].metric must be a non-empty string")
        if goal not in {"minimize", "maximize"}:
            raise PlanError(f"answer_rule.objectives[{index}].goal must be minimize or maximize")
        objectives.append(Objective(metric=metric, goal=goal, required=bool(item.get("required", False))))
    return tuple(objectives)


def load_plan(path: str | Path) -> ExperimentPlan:
    """Load the executable metadata from a validated ``experiment.md`` file."""
    plan_path = Path(path).expanduser().resolve()
    if not plan_path.is_file():
        raise FileNotFoundError(f"experiment plan does not exist: {plan_path}")
    try:
        text = plan_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise PlanError(f"could not read experiment plan: {exc}") from exc

    blocks = _yaml_blocks(text)
    modes = blocks.get("modes", [])
    components = blocks.get("components", [])
    answer_rule = blocks.get("answer_rule", {})
    budget = blocks.get("budget", {})
    seeds = blocks.get("seeds", {})
    deliverables = blocks.get("deliverables", [])

    if not isinstance(modes, list) or not all(isinstance(mode, str) for mode in modes):
        raise PlanError("modes must be a list of strings")
    if not isinstance(components, list) or not all(isinstance(item, dict) for item in components):
        raise PlanError("components must be a list of mappings")
    if not isinstance(answer_rule, dict):
        raise PlanError("answer_rule must be a mapping")
    if not isinstance(budget, dict):
        raise PlanError("budget must be a mapping")
    if not isinstance(seeds, dict):
        raise PlanError("seeds must be a mapping")
    if not isinstance(deliverables, list) or not all(isinstance(item, dict) for item in deliverables):
        raise PlanError("deliverables must be a list of mappings")

    return ExperimentPlan(
        path=plan_path,
        modes=tuple(modes),
        components=tuple(components),
        answer_rule=dict(answer_rule),
        objectives=_objectives(answer_rule),
        budget=ExecutionBudget(
            max_runs=_positive_int(budget.get("max_runs"), "max_runs"),
            max_wall_clock_min=_positive_number(budget.get("max_wall_clock_min"), "max_wall_clock_min"),
            max_revision_rounds=_nonnegative_int(budget.get("max_revision_rounds"), "max_revision_rounds"),
        ),
        seeds=dict(seeds),
        deliverables=tuple(deliverables),
        blocks=blocks,
    )


__all__ = ["ExecutionBudget", "ExperimentPlan", "Objective", "PlanError", "load_plan"]
