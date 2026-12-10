"""Direct Worker tools for the generic experiment execution foundation."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from ai import ToolCollection
from kernel.execution import Evaluation
from kernel.plan import PlanError, load_plan
from kernel.run import RunLedger

from .fs_policy import FsPolicy
from .scratch import make_scratch
from .script_runner import GUARD, _clean_env, resolve_runtime_module_path
from .tool_scope import tool_scope

_CLI = resolve_runtime_module_path(Path(__file__).resolve().parent.parent / "kernel" / "execute_cli.py")
_ROOT = _CLI.parent.parent
_GRACE_S = 120          # extra time beyond the contract's wall-clock budget before the child is killed
_DEFAULT_LIMIT_S = 3600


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


def _run_in_child(experiment, plan, evaluations):
    """Run the evaluations in a guarded child process. Returns (new ledger records, problem text or None)."""
    from shape_tools.runner import register_active_process, unregister_active_process

    ledger = RunLedger(experiment.runs_path)
    before = len(ledger.records())
    already_s = sum(r.duration_s for r in ledger.records())
    budget_s = plan.budget.max_wall_clock_min * 60 if plan.budget.max_wall_clock_min else None
    limit_s = max(_GRACE_S, budget_s - already_s + _GRACE_S) if budget_s else _DEFAULT_LIMIT_S

    policy = FsPolicy.for_experiment(experiment, tool_scope.project)
    policy.temp_dir.mkdir(parents=True, exist_ok=True)
    workdir = make_scratch("evals_")
    spec_path, result_path = workdir / "spec.json", workdir / "result.json"
    spec_path.write_text(json.dumps({
        "simulation": str(experiment.simulation_path),
        "experiment_dir": str(experiment.dir),
        "plan": str(experiment.design_path),
        "world_xml": (str(wx) if (wx := experiment.world_for_run()) else None),
        "evaluations": [e.__dict__ for e in evaluations],
    }), encoding="utf-8")

    env = _clean_env(policy)
    env["O5_NO_SCRIPT_PATH"] = "1"
    env["O5_ALLOW_SPAWN"] = "1"                      # evaluators may start ffmpeg or similar helpers
    env["PYTHONPATH"] = str(_ROOT) + (__import__("os").pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    problem = None
    proc = subprocess.Popen(
        [sys.executable, str(GUARD), str(_CLI), str(spec_path), str(result_path)],
        cwd=str(experiment.dir), env=env, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
    )
    register_active_process(proc)
    try:
        from .script_runner import _emit_step_progress, communicate_with_progress

        _emit_step_progress("run_evaluations", f"Evaluating {len(evaluations)} run(s)...")
        try:
            _, err = communicate_with_progress(
                proc,
                limit_s,
                tool_name="run_evaluations",
                label=f"{len(evaluations)} evaluation(s)",
            )
        except subprocess.TimeoutExpired:
            proc.kill()
            _, err = proc.communicate()
            problem = (f"simulation.py did not finish within {int(limit_s)}s and was stopped. Runs that finished are in runs.jsonl; "
                       "make evaluate() faster or reduce the number of evaluations per call.")
        else:
            if proc.returncode and proc.returncode < 0:
                problem = ("The evaluation process was stopped (cancelled) or crashed with signal "
                           f"{-proc.returncode}. Finished runs are kept in runs.jsonl.")
            elif proc.returncode:
                problem = f"The evaluation process failed (exit {proc.returncode}): {(err or '').strip()[-1500:]}"
    finally:
        unregister_active_process(proc)

    if problem is None and result_path.is_file():
        result = json.loads(result_path.read_text(encoding="utf-8"))
        if not result.get("success"):
            problem = result.get("error", "evaluation failed")
            tb = result.get("traceback")
            if tb:
                problem += "\n" + tb
    elif problem is None:
        problem = "The evaluation process produced no result."
    try:
        import shutil
        shutil.rmtree(workdir, ignore_errors=True)
    except Exception:
        pass
    return ledger.records()[before:], problem


_CLOUD_EVAL_THRESHOLD = 16


def _run_in_cloud(ctx, experiment, plan, evaluations):
    """Execute large evaluation sweeps via configured cloud compute and append results to RunLedger."""
    import shutil
    from tools.compute.gate import run_cloud_job

    ledger = RunLedger(experiment.runs_path)
    existing_records = ledger.records()
    already_s = sum(r.duration_s for r in existing_records)
    budget_s = plan.budget.max_wall_clock_min * 60 if plan.budget.max_wall_clock_min else None
    limit_s = max(_GRACE_S, budget_s - already_s + _GRACE_S) if budget_s else _DEFAULT_LIMIT_S
    remaining_runs = max(0, plan.budget.max_runs - len(existing_records)) if plan.budget.max_runs else None

    policy = FsPolicy.for_experiment(experiment, tool_scope.project)
    policy.temp_dir.mkdir(parents=True, exist_ok=True)
    workdir = make_scratch("cloud_evals_")
    try:
        evals_path = workdir / "evaluations.json"
        evals_path.write_text(
            json.dumps([e.__dict__ for e in evaluations]),
            encoding="utf-8",
        )
        input_files: dict[str, Path] = {
            "simulation.py": Path(experiment.simulation_path),
            "evaluations.json": evals_path,
        }
        input_dirs: dict[str, Path] = {}
        world_dir = Path(experiment.dir) / "world"
        if world_dir.is_dir():
            input_dirs["world"] = world_dir
        world_xml = experiment.world_for_run()
        if world_xml is not None and Path(world_xml).is_file():
            wx_path = Path(world_xml).resolve()
            expected = (world_dir / "world.xml").resolve()
            if not world_dir.is_dir() or wx_path != expected:
                staged_world = workdir / "world_stage"
                if world_dir.is_dir():
                    shutil.copytree(world_dir, staged_world, dirs_exist_ok=True)
                else:
                    staged_world.mkdir(parents=True, exist_ok=True)
                shutil.copy2(wx_path, staged_world / "world.xml")
                input_dirs["world"] = staged_world

        stage_out = workdir / "out"
        stage_out.mkdir(parents=True, exist_ok=True)
        res = run_cloud_job(
            ctx,
            exp_dir=Path(experiment.dir),
            artifacts_dir=stage_out,
            job_type="experiment_exec",
            manifest={
                "budget": {
                    "max_runs": remaining_runs,
                    "max_wall_clock_s": limit_s,
                },
            },
            input_files=input_files,
            input_dirs=input_dirs,
            step_label=f"Cloud evaluation ({len(evaluations)} runs)",
            timeout_s=float(limit_s + _GRACE_S),
        )
        if not res.get("ok"):
            return [], res.get("error") or "Cloud evaluation failed."

        new_records = []
        cloud_runs_path = stage_out / "runs.jsonl"
        if cloud_runs_path.is_file():
            for rec in RunLedger(cloud_runs_path).records():
                ledger.append(rec)
                new_records.append(rec)

        art_root = Path(experiment.dir) / "artifacts"
        for item in stage_out.rglob("*"):
            if not item.is_file() or item == cloud_runs_path:
                continue
            rel = item.relative_to(stage_out)
            dst = art_root / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, dst)

        if not new_records:
            return [], "Cloud evaluation finished without returning run records."
        return new_records, None
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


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
        evaluations = _evaluations(evaluations_json)
        world = tool_scope.active_world
        fallback = tool_scope.active_compute_ctx
        if len(evaluations) >= _CLOUD_EVAL_THRESHOLD:
            from types import SimpleNamespace
            from tools.compute.gate import decide_compute

            source = world if world is not None else fallback
            if source is not None and callable(getattr(source, "is_cancelled", None)):
                cancel_cb = source.is_cancelled
            elif source is not None:
                cancel_cb = lambda: bool(getattr(source, "_cancelled", False))
            else:
                cancel_cb = lambda: False

            ctx = SimpleNamespace(
                compute_config_dir=getattr(source, "compute_config_dir", None) if source is not None else None,
                compute_policy=getattr(source, "compute_policy", None) if source is not None else None,
                ask_user=getattr(source, "ask_user", None) if source is not None else None,
                reporter=getattr(source, "reporter", None) if source is not None else None,
                is_cancelled=cancel_cb,
            )
            if decide_compute(
                ctx,
                job_label=f"Run {len(evaluations)} simulation evaluations",
                est_local_desc="Large evaluation sweeps can run on configured cloud compute.",
                requires_gpu=False,
            ) == "cloud":
                records, problem = _run_in_cloud(ctx, experiment, plan, evaluations)
            else:
                records, problem = _run_in_child(experiment, plan, evaluations)
        else:
            records, problem = _run_in_child(experiment, plan, evaluations)
        out: dict[str, Any] = {
            "success": problem is None,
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
        if problem:
            out["error"] = problem
        return out
    except (FileNotFoundError, PlanError, RuntimeError, TypeError, ValueError) as exc:
        return {"success": False, "error": str(exc)}


@execution_tools
def read_run_records(stage: str | None = None, status: str | None = None, limit: int = 100, offset: int = 0) -> dict[str, Any]:
    """Read recorded evaluations from the active experiment's runs.jsonl ledger.

    Returns the matching records (oldest first, at most ``limit`` from ``offset``), the total match count and the counts
    by status, so a large ledger never floods the conversation. Page with ``offset``.

    Args:
        stage: Optional stage filter, such as search or validation.
        status: Optional status filter: succeeded, failed, or invalid.
        limit: Most records to return (1-500).
        offset: How many matching records to skip.
    """
    try:
        experiment = _experiment()
        records = RunLedger(experiment.runs_path).records()
        if stage:
            records = [record for record in records if record.stage == stage]
        if status:
            records = [record for record in records if record.status.value == status]
        limit = max(1, min(int(limit), 500))
        offset = max(0, int(offset))
        by_status: dict[str, int] = {}
        for record in records:
            by_status[record.status.value] = by_status.get(record.status.value, 0) + 1
        page = records[offset:offset + limit]
        return {
            "success": True,
            "runs_path": str(experiment.runs_path.relative_to(tool_scope.root)).replace("\\", "/"),
            "count": len(records),
            "by_status": by_status,
            "returned": len(page),
            "offset": offset,
            "truncated": offset + len(page) < len(records),
            "records": [record.to_dict() for record in page],
        }
    except (RuntimeError, ValueError) as exc:
        return {"success": False, "error": str(exc)}


__all__ = ["execution_tools", "read_run_records", "run_evaluations"]
