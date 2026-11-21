"""The humanoid kit: model builds, shipped walk skill finishes every course, workflow is registered."""
import pytest

mujoco = pytest.importorskip("mujoco")

from kits.robot.course import run_course
from kits.robot.humanoid import humanoid_xml


def test_model_compiles():
    m = mujoco.MjModel.from_xml_string(humanoid_xml('<geom name="floor" type="plane" size="5 5 .1" contype="1" conaffinity="2"/>'))
    assert m.nu == 21


@pytest.mark.parametrize("course", ["straight", "turns", "slalom"])
def test_shipped_skill_finishes_course(course):
    r = run_course(course, seconds=40)
    assert r["fell_at"] is None and r["finished"], r["distance"]


def test_workflow_registered():
    from workflows.registry import default_registry
    reg = default_registry()
    assert reg.get("robot_course") is not None
