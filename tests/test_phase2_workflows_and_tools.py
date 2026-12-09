"""Phase 2 audit tests: workflows, kits, tool sandboxing, catalog filtering, and shape builders."""
from __future__ import annotations

import inspect
import json
import types
import warnings
from pathlib import Path

import numpy as np
import pytest
import trimesh

from kernel.run import RunLedger, RunRecord, RunStatus
from project import Project
from tools.tool_scope import tool_scope
from workflows.base import WorkflowContext
from workflows.registry import default_registry


def test_all_registered_workflows_valid_and_unique(tmp_path):
    reg = default_registry()
    wfs = reg.all()
    assert len(wfs) >= 31
    assert len({w.id for w in wfs}) == len(wfs)
    assert len({w.tool_name for w in wfs}) == len(wfs)
    proj = Project(tmp_path / "proj")
    ctx = WorkflowContext(project=proj)
    for wf in wfs:
        assert wf.title
        assert wf.description
        t = wf.as_tool(ctx)
        assert callable(t) and t.__name__ == wf.tool_name


def test_surrogate_optimize_writes_table_sensitivity_and_handles_over_6_rows(tmp_path):
    pytest.importorskip("torch")
    from workflows.surrogate_optimize import SurrogateOptimizeWorkflow

    proj = Project(tmp_path / "proj")
    exp = proj.experiment(prompt="surrogate test")
    ledger = RunLedger(exp.runs_path)
    for i in range(8):
        x1 = 10.0 + i * 5.0
        x2 = 1.0 + i * 0.5
        ledger.append(
            RunRecord(
                run_id=f"r_{i}",
                candidate_id=f"cand_{i}",
                scenario_id="s1",
                seed=i,
                stage="search",
                candidate={"stiffness": x1, "damping": x2},
                scenario={},
                started_at="2026-01-01T00:00:00Z",
                finished_at="2026-01-01T00:00:01Z",
                duration_s=1.0,
                status=RunStatus.SUCCEEDED,
                metrics={"stiffness": x1, "damping": x2, "peak_g": 100.0 - 1.2 * x1 + 4.0 * x2},
            )
        )

    ctx = WorkflowContext(project=proj, experiment=exp)
    res = SurrogateOptimizeWorkflow().run(ctx, target_metric="peak_g", candidate_count=50, goal="minimize")
    assert res["success"] is True
    assert "optimal_candidates.md" in res["artifacts"]
    assert "sensitivity_ranking.png" in res["artifacts"]
    assert (exp.artifacts_dir / "sensitivity_ranking.png").exists()
    md = (exp.artifacts_dir / "optimal_candidates.md").read_text(encoding="utf-8")
    assert "stiffness" in md and "damping" in md and "predicted_peak_g" in md
    assert "| " in md and "**" in md
    assert "optimal =" not in res["summary"]
    assert (
        "Top parameter driver: stiffness." in res["summary"]
        or "Top parameter driver: damping." in res["summary"]
    )


def test_seismic_structural_writes_nonempty_markdown_table(tmp_path):
    from workflows.seismic_structural import SeismicStructuralWorkflow

    proj = Project(tmp_path / "proj")
    exp = proj.experiment(prompt="seismic test")
    ctx = WorkflowContext(project=proj, experiment=exp)
    res = SeismicStructuralWorkflow().run(ctx, floors=2, steps=50, amplitude_m=0.02, freq_hz=2.0)
    assert res["success"] is True
    assert "seismic_report.md" in res["artifacts"]
    md = (exp.artifacts_dir / "seismic_report.md").read_text(encoding="utf-8")
    assert "| Story |" in md and "Story 1" in md


def test_world_service_forwards_references_and_env_keeps_warnings(monkeypatch, tmp_path):
    from workflows._world_service import create_world
    from shape.environment import Environment
    import shape.environment as env_mod

    proj = Project(tmp_path / "proj")
    seen = {}

    class _FakeEnv:
        def __init__(self, project, *, reporter=None, files=None, model=None, **kw):
            seen["files"] = files
            self.used_fallback = False

        def generate(self, prompt):
            proj.world_xml.write_text("<mujoco/>", encoding="utf-8")
            return proj.world_xml

    monkeypatch.setattr(env_mod, "Environment", _FakeEnv)
    ctx = WorkflowContext(project=proj)
    res = create_world(ctx, prompt="make hills", references=["ref1.png"])
    assert res["success"] is True
    assert seen["files"] == ["ref1.png"]

    def _boom(*a, **k):
        raise RuntimeError("offline boom")

    monkeypatch.setattr(env_mod, "Agent", _boom)
    e = Environment(proj)
    assert any("Agent initialization deferred: offline boom" in w for w in e.warnings)


def test_robot_font_exists_and_rl_training_props_and_world_packaging():
    from workflows.rl_training import RLTrainingWorkflow
    wf = RLTrainingWorkflow()
    assert wf.id == "rl_training"
    assert wf.tool_name == "run_rl_training"
    assert "project_world" in wf.description

    figtree = Path(__file__).resolve().parent.parent / "libs" / "o5_studio" / "o5_studio" / "assets" / "fonts" / "Figtree" / "Figtree-600.ttf"
    assert figtree.is_file()


def test_blender_visual_physics_defaults_classroom_guard_and_custom_failure(tmp_path):
    from workflows.blender_visual_physics import BlenderVisualPhysicsWorkflow
    wf = BlenderVisualPhysicsWorkflow()
    proj = Project(tmp_path / "proj")
    ctx = WorkflowContext(project=proj)

    sig_run = inspect.signature(wf.run)
    sig_tool = inspect.signature(wf.as_tool(ctx))
    assert sig_run.parameters["frames"].default == sig_tool.parameters["frames"].default == 0

    res_custom = wf.run(ctx, action="custom_script")
    assert res_custom["success"] is False and "simulation.py" in res_custom["summary"]

    res_class = wf.run(ctx, action="classroom_spin", preset="none")
    assert res_class["success"] is False and "classroom" in res_class["summary"].lower()

    exp = proj.experiment(prompt="fail_script")
    (exp.dir / "simulation.py").write_text("import sys\nsys.stderr.write('boom')\nsys.exit(2)\n", encoding="utf-8")
    res_fail = wf.run(WorkflowContext(project=proj, experiment=exp), action="custom_script", frames=24)
    assert res_fail["success"] is False
    assert "successfully" not in res_fail["summary"].lower()
    assert "failed" in res_fail["summary"].lower()


def test_vision_surrogates_shell_catalog_workspace_and_execution_scoping(tmp_path):
    proj = Project(tmp_path / "proj")
    exp = proj.experiment(prompt="scope test")
    proj_img = proj.dir / "ref.png"
    proj_img.write_bytes(b"\x89PNG\r\n\x1a\n")
    tool_scope.set_context(project=proj, experiment=exp)

    # vision_tools handles project-root readable files outside experiment root
    from tools.vision_tools import attach_file
    tr = attach_file(str(proj_img))
    assert tr.output["success"] is True

    # surrogate store & generate_candidate_space enforce path containment
    from tools.surrogates.store import load_dataset
    from tools.surrogates import surrogate_tools
    with pytest.raises(ValueError):
        load_dataset(str(tmp_path / "outside.csv"))
    gen_res = surrogate_tools.get("generate_candidate_space")(
        parameter_ranges={"x": {"min": 0.0, "max": 1.0}},
        num_samples=5,
        output_path=str(tmp_path / "escape.csv"),
    )
    assert gen_res["success"] is False

    # o5_studio Workspace.safe refuses project-level overwrites during experiment
    from libs.o5_studio.o5_studio._core import Workspace
    ws = Workspace()
    with pytest.raises(ValueError, match="project-level"):
        ws.safe("project.json")

    # Worker catalog_tools excludes deck & qa tools Worker isn't bound to
    from tools.worker_toolset import agent_artifact_tools
    cat = agent_artifact_tools.funcs["get_toolkit_catalog"]() if hasattr(agent_artifact_tools, "funcs") else {
        fn.__name__: fn for fn, _ in agent_artifact_tools._tools
    }["get_toolkit_catalog"]()
    assert "build_results_deck" in cat["catalog"]
    assert "check_numbers" not in cat["catalog"]
    assert "create_deck" not in cat["catalog"]

    # shell_tools blocks shells and escapes even when experiment=None (WorldGen scope)
    from tools.shell_tools import run_shell, run_command
    tool_scope.set_context(project=proj, experiment=None)
    # Force clearing experiment since set_context preserves _default_experiment unless set
    tool_scope._default_experiment = None
    tool_scope._bound_experiment.set(None)
    tool_scope._default_root = proj.dir.resolve()
    tool_scope._bound_root.set(proj.dir.resolve())
    assert run_shell("echo hi")["success"] is False
    assert run_command(["bash", "-c", "echo hi"])["success"] is False
    assert run_command(["python", "-c", "print(1)"])["success"] is False

    # RipgrepSearcher handles dash-prefixed patterns safely without treating as CLI flags
    from tools.code_search import RipgrepSearcher
    src = Path(inspect.getsourcefile(RipgrepSearcher))
    assert "'-e', pattern, '--', path" in src.read_text(encoding="utf-8")


def test_shapes_and_blend_to_mujoco_geometry_none():
    import mujoco
    from shape.parts.shapes import ball, domino_chain, payload_container
    from shape.utils.blend_to_mujoco.geometry import _plan

    spec = mujoco.MjSpec()
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        ball(spec, "b1", [0, 0, 1], 0.1, 1.0, velocity=[1, 0, 0])
        domino_chain(spec, [[0, 0, 0]], [0.0], spacing_scale=1.2)
    assert len(w) == 2

    res = payload_container(spec, [0, 0, 0.5], suspension_stiffness=200.0, suspension_damping=2.0, stroke=0.08)
    m = spec.compile()
    j_id = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_JOINT, f"{res['container']}_sx")
    assert tuple(m.jnt_range[j_id]) == pytest.approx((-0.08, 0.08))

    mesh = trimesh.creation.box(extents=[1, 1, 1])
    plan = _plan(mesh, "none", {}, allow_split=True)
    assert plan.method == "none" and plan.geoms == []
