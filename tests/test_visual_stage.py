"""Cinematic stage helpers (pure maths) and the visual-physics workflow's actions without rendering."""
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from shape_tools import stage


def test_smoothing_keeps_length_and_flattens_spike():
    out = stage.gaussian_smooth([0, 0, 0, 10, 0, 0, 0], 1.5)
    assert len(out) == 7 and max(out) < 10 and out.index(max(out)) == 3 and abs(out[2] - out[4]) < 1e-9


def test_robust_center_ignores_a_flung_body():
    pts = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 0), (0.5, 0.5, 0), (200, 0, 0)]
    center, radius = stage.robust_center_radius(pts, 0.8)
    assert abs(center[0] - 0.75) < 1 and radius < 3


def test_fit_distance_grows_with_radius_and_margin():
    a = stage.fit_distance(2, 30, 50, 1.2)
    assert stage.fit_distance(4, 30, 50, 1.2) == pytest.approx(2 * a)
    assert stage.fit_distance(2, 30, 50, 2.0) > a


def test_milestones_cover_both_ends():
    m = stage.milestone_frames(120, 5)
    assert m[0] == 1 and m[-1] == 120 and len(m) == 5
    assert stage.milestone_frames(1, 5) == [1]


def test_judge_flags_dark_blank_and_flat_frames():
    np = pytest.importorskip("numpy")
    dark = stage.luma_stats(np.zeros((40, 40, 3)))
    assert "too dark" in stage.judge_stats(dark)
    flat = stage.luma_stats(np.full((40, 40, 3), 0.5))
    assert any("blank" in p or "flat" in p for p in stage.judge_stats(flat))
    rng = np.random.default_rng(1)
    ok = stage.luma_stats(np.clip(rng.normal(0.45, 0.2, (60, 60, 3)), 0, 1))
    assert stage.judge_stats(ok) == []


def test_exposure_correction_direction_and_clamp():
    assert stage.exposure_correction(0.1) > 0
    assert stage.exposure_correction(0.8) < 0
    assert abs(stage.exposure_correction(0.001)) <= 1.5


class _Exp:
    def __init__(self, d):
        self.dir = Path(d)
        self.artifacts_dir = self.dir / "artifacts"
        self.id = "t"


class _Proj:
    def __init__(self, d):
        self.dir = Path(d)

    def experiment(self):
        return _Exp(self.dir / "exp")


bpy = pytest.importorskip("bpy")


@pytest.mark.parametrize("action,kw", [
    ("rigid_body_drop", {"shape": "mixed", "object_count": 6}),
    ("tower_collapse", {"object_count": 8}),
    ("room_shake", {}),
])
def test_actions_bake_direct_camera_and_write_telemetry(tmp_path, action, kw):
    from workflows.base import WorkflowContext
    from workflows.blender_visual_physics import BlenderVisualPhysicsWorkflow

    ctx = WorkflowContext(project=_Proj(tmp_path))
    r = BlenderVisualPhysicsWorkflow().run(ctx, action=action, frames=24, fps=24, render_mode="none", **kw)
    assert r["success"], r
    assert r["camera"]["mode"] != "scene camera (kept)" or action == "room_shake"
    out = tmp_path / "exp" / "artifacts"
    assert (out / "animated_scene.glb").is_file() and (out / "motion_telemetry.csv").is_file()


def test_tower_collapse_ball_actually_moves(tmp_path):
    """Regression: rigid_body has no linear_velocity, so the old action crashed. The ball must now reach the wall."""
    import bpy as b
    from workflows.base import WorkflowContext
    from workflows.blender_visual_physics import BlenderVisualPhysicsWorkflow

    ctx = WorkflowContext(project=_Proj(tmp_path))
    r = BlenderVisualPhysicsWorkflow().run(ctx, action="tower_collapse", frames=30, fps=24, render_mode="none")
    assert r["success"]
    scene = b.context.scene
    ball = b.data.objects["Wrecking_Ball"]
    scene.frame_set(1)
    x0 = ball.matrix_world.translation.x
    scene.frame_set(30)
    assert ball.matrix_world.translation.x > x0 + 3.0
