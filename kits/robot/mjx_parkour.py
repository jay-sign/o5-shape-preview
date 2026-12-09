"""MJX / GPU locomotion parkour specification & plant builder (lazy JAX import so CPU runtime stays dependency-free)."""
from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

RUINS_DIR = Path(__file__).resolve().parent / "references" / "ruins_parkour"

DT = 0.02
KINDS = ["none", "climb", "trunk", "jump", "crouch", "dodge"]
EXPERT_KIND = {"wall": 1, "steps": 1, "trunk": 2, "gap": 3, "crouch": 4, "dodge": 5}
OBS_BLOCKS = [
    ("joint_pos", 21), ("joint_vel", 21),
    ("torso_quat", 4), ("lin_vel", 3), ("ang_vel", 3), ("up", 3),
    ("foot_loaded", 2), ("foot_height", 2),
    ("last_action", 21), ("prev_action", 21),
    ("command", 3),
    ("gait_clock", 2), ("pelvis_height", 1),
    ("terrain_ahead", 27),
    ("ceiling_ahead", 21),
]
OBS_SIZE = sum(n for _, n in OBS_BLOCKS)
GROUND_X = np.linspace(-0.5, 4.0, 9)
GROUND_Y = np.array([-0.7, 0.0, 0.7])
CEIL_X = np.linspace(-0.3, 3.5, 7)
CEIL_Y = np.array([-0.35, 0.0, 0.35])

ACTION_ALPHA = 0.6
POLICY_HIDDEN = (512, 256, 128)
VALUE_HIDDEN = (512, 256, 128)
OBSTACLE_SPEED = (None, 0.8, 1.1, 2.4, 0.8, 1.1)
SIM = dict(iterations=8, ls_iterations=6)
DIM_LO = (0.0, 0.08, 0.15, 0.40, 1.60, 0.0)
DIM_HI = (0.0, 0.40, 0.60, 1.85, 1.22, 0.0)
DODGE_H = (0.30, 0.42, 0.95)
DODGE_W = (0.84, 0.90, 0.64)
DODGE_L = (0.92, 1.0, 0.70)


def command_speed(xp, kind, dist, v_clear):
    table = xp.asarray([v_clear if v is None else v for v in OBSTACLE_SPEED], dtype="float32")
    blend = xp.clip((8.0 - dist) / 5.0, 0.0, 1.0)
    return v_clear + (table[kind] - v_clear) * blend


def build_plant_xml(course: bool = False) -> str:
    """Return MuJoCo XML string with calibrated torque envelopes & sensors from physics_design.json."""
    source = RUINS_DIR / ("candidate_on_course.xml" if course else "candidate_humanoid.xml")
    root = ET.parse(source).getroot()
    design = json.loads((RUINS_DIR / "physics_design.json").read_text(encoding="utf-8"))
    for asset in root.iter():
        if "file" in asset.attrib:
            asset.set("file", str((source.parent / asset.get("file")).resolve()))
    actuators = root.find("actuator")
    names = [x.get("joint") for x in actuators]
    actuators.clear()
    joints = {x.get("name"): x for x in root.findall(".//joint")}
    for name in names:
        env = design["actuator_envelopes"][name]
        peak = env["peak_torque_nm"]
        ET.SubElement(
            actuators, "position", name=name, joint=name,
            kp=str(env["initial_kp_nm_rad"]), kv=str(env["initial_kd_nm_s_rad"]),
            ctrllimited="true", ctrlrange=joints[name].get("range"),
            forcelimited="true", forcerange=f"{-peak} {peak}",
        )
    sensors = root.find("sensor")
    if sensors is None:
        sensors = ET.SubElement(root, "sensor")
    sensors.clear()
    for tag, name, body in [
        ("framequat", "root_quat", "pelvis"),
        ("framelinvel", "root_velocity", "pelvis"),
        ("frameangvel", "root_angular_velocity", "pelvis"),
        ("framezaxis", "torso_up", "torso"),
        ("framepos", "left_foot_position", "left_foot"),
        ("framepos", "right_foot_position", "right_foot"),
    ]:
        ET.SubElement(sensors, tag, name=name, objtype="body", objname=body)
    ET.SubElement(sensors, "subtreecom", name="whole_com", body="pelvis")
    ET.SubElement(sensors, "subtreelinvel", name="whole_com_velocity", body="pelvis")
    bodies = {b.get("name"): b for b in root.findall(".//body")}
    for name, body, pos, size in [
        ("left_load", "left_foot", "0.04 0 -0.035", ".15 .065 .065"),
        ("right_load", "right_foot", "0.04 0 -0.035", ".15 .065 .065"),
        ("head_load", "torso", "0 0 .535", ".09 .085 .10"),
        ("chest_load", "torso", "0 0 .29", ".11 .17 .11"),
        ("hips_load", "pelvis", "0 0 0", ".11 .20 .11"),
    ]:
        ET.SubElement(bodies[body], "site", name=name + "_site", type="box", pos=pos, size=size, rgba="0 0 0 0")
        ET.SubElement(sensors, "touch", name=name, site=name + "_site")
    for name in names:
        ET.SubElement(sensors, "actuatorfrc", name=name + "_torque", actuator=name)
    root.find("option").set("integrator", "implicitfast")
    return ET.tostring(root, encoding="unicode")


def make_mjx_parkour_env(kind: str = "jump", dimension: float = 1.2):
    """Create a GPU-ready Brax/MJX ParkourTask if ``jax``, ``brax``, and ``mujoco.mjx`` are installed."""
    try:
        import jax
        import jax.numpy as jp
        from mujoco import mjx  # noqa: F401
        from brax.envs.base import Env  # noqa: F401
    except ImportError as exc:
        raise RuntimeError(
            "MJX GPU parkour environments require 'jax', 'brax', and 'mujoco-mjx' (available on GPU workers; use CPU MuJoCo via kits.robot.course or kits.robot.parkour locally)."
        ) from exc
    return {"kind": kind, "dimension": float(dimension), "xml": build_plant_xml(course=False), "jax_devices": len(jax.devices()), "obs_size": OBS_SIZE, "jp_ready": bool(jp)}
