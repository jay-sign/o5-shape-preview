from pathlib import Path

from project import Project
from shape.environment import Environment


def _env(tmp_path):
    e = Environment.__new__(Environment)       # skip agent/provider setup; only the control flow is under test
    e.project = Project(tmp_path / "p")
    e.warnings, e.phases_run, e.used_fallback = [], [], False
    e._cancelled, e._salvage_tried, e._started_at = False, False, None
    e.warn = lambda m: e.warnings.append(m)
    e._prepare = lambda: None
    e._phase_design = lambda p: None
    e._phase_generate = lambda p: None
    return e


def test_toolkit_supports_in_and_remove_of_missing_tool():
    from ai import ToolKit
    kit = ToolKit.__new__(ToolKit)
    kit._declarations, kit._handlers = [{"name": "a"}], {"a": print}
    assert "a" in kit and "b" not in kit
    assert kit.remove("b") is False and kit.remove("a") is True and "a" not in kit


def test_failed_review_still_compiles_the_built_scene(tmp_path):
    e = _env(tmp_path)
    compiled = []

    def boom(p): raise TypeError("argument of type 'ToolKit' is not iterable")

    def compile_(p):
        compiled.append(p); e.project.world_xml.write_text("<mujoco model='real'/>")

    e._phase_review, e._compile_mujoco_world = boom, compile_
    e._generate_procedural_fallback_world = lambda p: (_ for _ in ()).throw(AssertionError("must not fall back"))
    out = e.generate("a race track")
    assert compiled and out.read_text() == "<mujoco model='real'/>"
    assert not e.used_fallback and any("Review stopped early" in w for w in e.warnings)


def test_fallback_only_when_no_scene_exists(tmp_path):
    e = _env(tmp_path)
    e._phase_review = lambda p: None
    def bad(p): raise RuntimeError("converter exploded")
    e._compile_mujoco_world = bad
    e.scene_path = lambda: None
    made = []
    e._generate_procedural_fallback_world = lambda p: made.append(p) or e.project.world_xml.write_text("<mujoco/>")
    e.generate("x")
    assert made
