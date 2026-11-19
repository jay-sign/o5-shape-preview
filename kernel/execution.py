"""Generic execution of Worker-generated experiment programs.

``simulation.py`` always exposes ``evaluate(candidate, scenario, seed, run)``.
That function composes any native components it needs: MuJoCo, a future fluid
solver, an RL trainer, an optimizer, or ordinary Python. The executor never
chooses a single backend for the experiment.
"""
from __future__ import annotations

from dataclasses import dataclass
import importlib.util
from pathlib import Path
import time
from types import ModuleType
from typing import Any, Callable, Iterable
from uuid import uuid4

from .plan import ExperimentPlan
from .run import Run, RunLedger, RunRecord, file_hash


@dataclass(frozen=True)
class ExecutionBudget:
    """Runtime limits for one execution request."""

    max_runs: int | None = None
    max_wall_clock_s: float | None = None


@dataclass(frozen=True)
class Evaluation:
    """One concrete candidate, scenario, and seed combination."""

    candidate: dict[str, Any]
    scenario: dict[str, Any]
    seed: int
    candidate_id: str = "candidate"
    scenario_id: str = "scenario"
    stage: str = "search"


class PythonEvaluator:
    """Load a generated Python experiment with an ``evaluate`` function."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path).expanduser().resolve()
        if not self.path.is_file():
            raise FileNotFoundError(f"simulation program does not exist: {self.path}")
        self._module: ModuleType | None = None

    @property
    def module(self) -> ModuleType:
        if self._module is None:
            name = f"o5_experiment_{uuid4().hex}"
            spec = importlib.util.spec_from_file_location(name, self.path)
            if spec is None or spec.loader is None:
                raise RuntimeError(f"could not load simulation program: {self.path}")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            self._module = module
        return self._module

    @property
    def evaluate(self) -> Callable[[dict[str, Any], dict[str, Any], int, Run], Any]:
        value = getattr(self.module, "evaluate", None)
        if not callable(value):
            raise TypeError(f"{self.path.name} must define evaluate(candidate, scenario, seed, run)")
        return value

def _effective_budget(plan: ExperimentPlan | None, budget: ExecutionBudget | None) -> ExecutionBudget:
    if budget is not None:
        return budget
    if plan is None:
        return ExecutionBudget()
    return ExecutionBudget(
        max_runs=plan.budget.max_runs,
        max_wall_clock_s=(plan.budget.max_wall_clock_min * 60 if plan.budget.max_wall_clock_min else None),
    )


def execute(
    simulation_path: str | Path,
    experiment_dir: str | Path,
    evaluations: Iterable[Evaluation],
    *,
    plan: ExperimentPlan | None = None,
    budget: ExecutionBudget | None = None,
    world_xml_path: str | Path | None = None,
) -> list[RunRecord]:
    """Execute generated evaluations and append one record for every attempt.

    The generated ``evaluate`` function may call ``run.metric``, ``run.event``,
    ``run.series``, ``run.attach``, and ``run.warn``.  A returned mapping is
    treated as final metrics for convenience.  Exceptions never erase partial
    evidence: they become failed records in ``runs.jsonl``.
    """
    root = Path(experiment_dir).expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"experiment directory does not exist: {root}")
    program = PythonEvaluator(simulation_path)
    limit = _effective_budget(plan, budget)
    if limit.max_runs is not None and limit.max_runs <= 0:
        raise ValueError("max_runs must be positive")
    if limit.max_wall_clock_s is not None and limit.max_wall_clock_s <= 0:
        raise ValueError("max_wall_clock_s must be positive")

    ledger = RunLedger(root / "runs.jsonl")
    existing_records = ledger.records()
    existing_duration_s = sum(record.duration_s for record in existing_records)
    provenance = {
        "experiment_md_sha256": file_hash(plan.path) if plan else file_hash(root / "experiment.md") or "",
        "simulation_py_sha256": file_hash(program.path) or "",
    }
    if world_xml_path is not None:
        provenance["world_xml_sha256"] = file_hash(world_xml_path) or ""
    started = time.monotonic()
    records: list[RunRecord] = []
    evaluate_fn: Callable[..., Any] | None = None     # loaded once: re-running a broken module per run repeats its side effects

    for evaluation in evaluations:
        if limit.max_runs is not None and len(existing_records) + len(records) >= limit.max_runs:
            break
        if limit.max_wall_clock_s is not None and (
            existing_duration_s + time.monotonic() - started >= limit.max_wall_clock_s
        ):
            break

        run = Run(
            ledger,
            experiment_dir=root,
            candidate_id=evaluation.candidate_id,
            scenario_id=evaluation.scenario_id,
            candidate=evaluation.candidate,
            scenario=evaluation.scenario,
            seed=evaluation.seed,
            stage=evaluation.stage,
            provenance=provenance,
            world_xml_path=world_xml_path,
        )
        loading = evaluate_fn is None
        try:
            if loading:
                evaluate_fn = program.evaluate
            result = evaluate_fn(evaluation.candidate, evaluation.scenario, evaluation.seed, run)
            if isinstance(result, dict):
                for name, value in result.items():
                    run.metric(name, value)
            records.append(run.finish())
        except (Exception, SystemExit) as exc:
            # SystemExit too: a stray sys.exit() in generated code must become a failed record, not end the executor.
            message = f"{type(exc).__name__}: {exc}"
            if loading and evaluate_fn is None:
                message = f"simulation program could not be loaded: {message}"
            records.append(run.fail(message))
            if loading and evaluate_fn is None:
                break                                    # every further run would fail the same way
    return records


__all__ = ["Evaluation", "ExecutionBudget", "PythonEvaluator", "execute"]
