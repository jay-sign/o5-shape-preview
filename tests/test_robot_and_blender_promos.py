"""Tests for promoted Ruins Runner parkour tools and Blender Physics starter presets."""
from pathlib import Path
import numpy as np

from project import Project
from workflows.base import WorkflowContext


def _ctx(tmp_path):
    return WorkflowContext(project=Project(tmp_path / "p"), experiment=None, reporter=None, cancel_token=lambda: False)


def test_ruins_parkour_ik_solver_and_qa(tmp_path):
    from kits.robot.parkour import Track, Rig, solve_parkour, make_parkour_animation
    tr = Track()
    assert tr.length > 100.0
    rig = Rig()
    assert len(rig.names) == 12
    # Quick short smoke on make_parkour_animation
    rep = make_parkour_animation(tmp_path / "anim", qa=True, qa_every=40)
    assert rep["frames"] > 100 and rep["path_m"] > 100
    assert (tmp_path / "anim" / "trajectory.npz").is_file()
    assert rep["qa"]["max_foot_ground_penetration_m"] < 0.08


def test_mjx_parkour_spec_imports_cleanly_without_jax():
    from kits.robot import mjx_parkour as mp
    assert mp.OBS_SIZE == 155
    xml_str = mp.build_plant_xml(course=False)
    assert "pelvis" in xml_str and "implicitfast" in xml_str


def test_lighting_and_blender_presets_and_workflow(tmp_path):
    from shape_tools import lighting
    from kits.blender_physics.presets import STARTERS
    from workflows.blender_visual_physics import BlenderVisualPhysicsWorkflow

    assert {"orbital", "golden_classroom"} <= set(lighting.presets())
    assert set(STARTERS) == {"camper_highway", "classroom", "orbital_deck"}

    ctx = _ctx(tmp_path)
    r = BlenderVisualPhysicsWorkflow().run(ctx, action="classroom_spin", frames=6, render_mode="none")
    assert r["success"], r
    assert "animated_scene.glb" in r["artifacts"]

    ctx2 = _ctx(tmp_path / "camper")
    r2 = BlenderVisualPhysicsWorkflow().run(ctx2, action="vehicle_drive", preset="camper_highway", frames=6, render_mode="none")
    assert r2["success"], r2
    assert "telemetry.csv" in r2["artifacts"]
