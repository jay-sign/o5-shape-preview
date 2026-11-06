"""Direct Worker tools for the generic experiment execution foundation."""
from __future__ import annotations

import json
from typing import Any

from ai import ToolCollection
from kernel.execution import Evaluation, execute
from kernel.plan import PlanError, load_plan
from kernel.run import RunLedger

from .tool_scope import tool_scope


execution_tools = ToolCollection()


def _experiment():
    experiment = tool_scope.active_experiment
    if experiment is None or not hasattr(experiment, "dir"):
        raise RuntimeError("run_evaluations requires an active Experiment context")
    return experiment


def _evaluations(value: str) -> list[Evaluation]:
    try:
        items = json.loads(value)
    except json.JSONDecodeError as exc:
        raise ValueError(f"evaluations_json is not valid JSON: {exc.msg}") from exc
    if not isinstance(items, list) or not items:
        raise ValueError("evaluations_json must be a non-empty JSON list")

    evaluations: list[Evaluation] = []
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            raise ValueError(f"evaluations_json[{index}] must be an object")
        candidate = item.get("candidate", {})
        scenario = item.get("scenario", {})
        seed = item.get("seed")
        if not isinstance(candidate, dict) or not isinstance(scenario, dict):
            raise ValueError(f"evaluations_json[{index}] candidate and scenario must be objects")
        if not isinstance(seed, int) or isinstance(seed, bool):
            raise ValueError(f"evaluations_json[{index}] seed must be an integer")
        evaluations.append(
            Evaluation(
                candidate=candidate,
                scenario=scenario,
                seed=seed,
                candidate_id=str(item.get("candidate_id", f"candidate_{index + 1}")),
                scenario_id=str(item.get("scenario_id", f"scenario_{index + 1}")),
                stage=str(item.get("stage", "search")),
            )
        )
    return evaluations


@execution_tools
def run_evaluations(evaluations_json: str) -> dict[str, Any]:
    """Run recorded evaluations defined by the active experiment's simulation.py.

    Each JSON list item has ``candidate``, ``scenario``, ``seed``, and optional
    ``candidate_id``, ``scenario_id``, and ``stage``. The frozen experiment.md
    budget is enforced. Every attempt, including failures, is appended to
    ``runs.jsonl`` automatically. A MuJoCo component is called from the
    experiment's general ``evaluate`` function, alongside any other components.

    Args:
        evaluations_json: Non-empty JSON list of evaluation inputs.
    """
    try:
        experiment = _experiment()
        plan = load_plan(experiment.design_path)
        records = execute(
            experiment.simulation_path,
            experiment.dir,
            _evaluations(evaluations_json),
            plan=plan,
            world_xml_path=experiment.project.world_xml,
        )
        return {
            "success": True,
            "runs_path": str(experiment.runs_path.relative_to(tool_scope.root)).replace("\\", "/"),
            "records": [
                {
                    "run_id": record.run_id,
                    "candidate_id": record.candidate_id,
                    "scenario_id": record.scenario_id,
                    "seed": record.seed,
                    "stage": record.stage,
                    "status": record.status.value,
                    "metrics": record.metrics,
                    "error": record.error,
                }
                for record in records
            ],
        }
    except (FileNotFoundError, PlanError, RuntimeError, TypeError, ValueError) as exc:
        return {"success": False, "error": str(exc)}


@execution_tools
def read_run_records(stage: str | None = None, status: str | None = None) -> dict[str, Any]:
    """Read recorded evaluations from the active experiment's runs.jsonl ledger.

    Args:
        stage: Optional stage filter, such as search or validation.
        status: Optional status filter: succeeded, failed, or invalid.
    """
    try:
        experiment = _experiment()
        records = RunLedger(experiment.runs_path).records()
        if stage:
            records = [record for record in records if record.stage == stage]
        if status:
            records = [record for record in records if record.status.value == status]
        return {
            "success": True,
            "runs_path": str(experiment.runs_path.relative_to(tool_scope.root)).replace("\\", "/"),
            "count": len(records),
            "records": [record.to_dict() for record in records],
        }
    except (RuntimeError, ValueError) as exc:
        return {"success": False, "error": str(exc)}


__all__ = ["execution_tools", "read_run_records", "run_evaluations"]
