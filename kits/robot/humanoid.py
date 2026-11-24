"""A humanoid for MuJoCo: 1.75 m, 60 kg, with feet and ankles so it can balance and walk.

``humanoid_xml(world_xml)`` returns a full MJCF model. The body is built from capsules and boxes
with position-controlled joints (set a target angle, the joint's PD does the rest), so a controller
just writes joint targets. ``JOINTS`` lists the controllable joints in actuator order.

Axes: x forward, y left, z up. Hip, knee and ankle pitch are positive for flexion (knee bends,
thigh swings forward, toes come up).
"""
from __future__ import annotations

PELVIS_Z = 0.94   # pelvis height when standing

# name, kp (N·m/rad), kv (N·m·s/rad), force limit (N·m)
_JOINT_GAINS = {
    "abdomen_y": (260, 26, 200), "abdomen_x": (260, 26, 200), "abdomen_z": (160, 16, 120),
    "hip_x": (360, 28, 260), "hip_z": (220, 22, 160), "hip_y": (460, 36, 330), "knee": (420, 32, 320),
    "ankle_y": (260, 22, 170), "ankle_x": (160, 16, 100),
    "shoulder_y": (50, 5, 45), "shoulder_x": (50, 5, 45), "elbow": (30, 3, 30),
}

JOINTS = (
    ["abdomen_y", "abdomen_x", "abdomen_z"]
    + [f"{s}_{j}" for s in ("right", "left") for j in ("hip_x", "hip_z", "hip_y", "knee", "ankle_y", "ankle_x")]
    + [f"{s}_{j}" for s in ("right", "left") for j in ("shoulder_y", "shoulder_x", "elbow")]
)


def force_limits() -> dict[str, float]:
    """Torque limit per joint name (N·m)."""
    out = {}
    for name in JOINTS:
        base = name.split("_", 1)[1] if name.startswith(("right_", "left_")) else name
        out[name] = float(_JOINT_GAINS[base][2])
    return out


def _joint(name, axis, rng, kind, armature=0.02, damping=1.5):
    return (f'<joint name="{name}" type="hinge" axis="{axis}" range="{rng[0]} {rng[1]}" limited="true" '
            f'armature="{armature}" damping="{damping}"/>')


def _leg(side: str, sy: float) -> str:
    g = "geom contype=\"2\" conaffinity=\"0\""
    return f'''
      <body name="{side}_thigh" pos="0 {sy * 0.09} -0.04">
        {_joint(f"{side}_hip_x", "1 0 0", (-0.55, 0.55), "hip_x")}
        {_joint(f"{side}_hip_z", "0 0 1", (-0.6, 0.6), "hip_z")}
        {_joint(f"{side}_hip_y", "0 -1 0", (-0.9, 1.9), "hip_y")}
        <{g} name="{side}_thigh" type="capsule" fromto="0 0 0 0 0 -0.42" size="0.066" rgba="0.2 0.25 0.35 1" mass="7.5"/>
        <body name="{side}_shin" pos="0 0 -0.42">
          {_joint(f"{side}_knee", "0 1 0", (0.0, 2.45), "knee")}
          <{g} name="{side}_shin" type="capsule" fromto="0 0 0 0 0 -0.40" size="0.052" rgba="0.2 0.25 0.35 1" mass="3.6"/>
          <body name="{side}_foot" pos="0 0 -0.42">
            {_joint(f"{side}_ankle_y", "0 -1 0", (-0.9, 0.6), "ankle_y")}
            {_joint(f"{side}_ankle_x", "1 0 0", (-0.35, 0.35), "ankle_x")}
            <{g} name="{side}_sole" type="box" pos="0.055 0 -0.035" size="0.135 0.052 0.025" friction="1.2 0.02 0.002" rgba="0.12 0.12 0.14 1" mass="1.1"/>
          </body>
        </body>
      </body>'''


def _arm(side: str, sy: float) -> str:
    g = "geom contype=\"2\" conaffinity=\"0\""
    return f'''
      <body name="{side}_upper_arm" pos="0 {sy * 0.21} 0.33">
        {_joint(f"{side}_shoulder_y", "0 -1 0", (-2.2, 1.5), "shoulder_y", 0.01, 0.8)}
        {_joint(f"{side}_shoulder_x", "1 0 0", (-1.4, 1.4), "shoulder_x", 0.01, 0.8)}
        <{g} name="{side}_uarm" type="capsule" fromto="0 0 0 0 0 -0.28" size="0.045" rgba="0.8 0.55 0.4 1" mass="1.8"/>
        <body name="{side}_lower_arm" pos="0 0 -0.28">
          {_joint(f"{side}_elbow", "0 1 0", (0.0, 2.3), "elbow", 0.01, 0.6)}
          <{g} name="{side}_larm" type="capsule" fromto="0 0 0 0 0 -0.25" size="0.037" rgba="0.8 0.55 0.4 1" mass="1.1"/>
          <{g} name="{side}_hand" type="sphere" pos="0 0 -0.29" size="0.045" rgba="0.8 0.55 0.4 1" mass="0.4"/>
        </body>
      </body>'''


def humanoid_xml(world_xml: str = "", start_xy: tuple[float, float] = (0.0, 0.0), yaw: float = 0.0, timestep: float = 0.004, extra_assets: str = "", actuation: str = "torque", body_xml: str = "") -> str:
    """Complete model: ``world_xml`` (floor, obstacles, markers) plus the humanoid standing at ``start_xy``.

    ``actuation="torque"`` gives torque motors (a controller computes torques); ``"position"`` gives PD servos (a controller writes joint targets).
    ``body_xml`` is the user's own robot body (see ``custom_body``): it replaces the bundled body, the actuators stay ours.
    """
    import math

    g = "geom contype=\"2\" conaffinity=\"0\""
    legs = _leg("right", -1) + _leg("left", 1)
    arms = _arm("right", -1) + _arm("left", 1)
    actuators = []
    for name in JOINTS:
        base = name.split("_", 1)[1] if name.startswith(("right_", "left_")) else name
        kp, kv, fl = _JOINT_GAINS[base]
        if actuation == "position":
            actuators.append(f'<position name="{name}" joint="{name}" kp="{kp}" kv="{kv}" forcelimited="true" forcerange="-{fl} {fl}"/>')
        else:
            actuators.append(f'<motor name="{name}" joint="{name}" gear="1" ctrllimited="true" ctrlrange="-{fl} {fl}"/>')
    qz = math.sin(yaw / 2); qw = math.cos(yaw / 2)
    if body_xml:
        import xml.etree.ElementTree as ET
        root = ET.fromstring(body_xml)
        root.set("pos", f"{start_xy[0]} {start_xy[1]} {root.get('pos', f'0 0 {PELVIS_Z}').split()[2]}")
        root.set("quat", f"{qw} 0 0 {qz}")
        body = ET.tostring(root, encoding="unicode")
    else:
        body = f'''<body name="pelvis" pos="{start_xy[0]} {start_xy[1]} {PELVIS_Z}" quat="{qw} 0 0 {qz}">
      <freejoint name="root"/>
      <{g} name="hips" type="capsule" fromto="0 -0.09 0 0 0.09 0" size="0.09" rgba="0.2 0.25 0.35 1" mass="12"/>
      <body name="torso" pos="0 0 0.08">
        {_joint("abdomen_y", "0 1 0", (-0.6, 0.5), "abdomen_y", 0.03, 3)}
        {_joint("abdomen_x", "1 0 0", (-0.4, 0.4), "abdomen_x", 0.03, 3)}
        {_joint("abdomen_z", "0 0 1", (-0.6, 0.6), "abdomen_z", 0.03, 3)}
        <{g} name="spine" type="capsule" fromto="0 0 0 0 0 0.26" size="0.075" rgba="0.85 0.35 0.2 1" mass="8"/>
        <{g} name="chest" type="capsule" fromto="0 -0.1 0.3 0 0.1 0.3" size="0.1" rgba="0.85 0.35 0.2 1" mass="12"/>
        <{g} name="head" type="sphere" pos="0.01 0 0.56" size="0.105" rgba="0.8 0.55 0.4 1" mass="4.5"/>
        <site name="head_cam" pos="0.09 0 0.56" size="0.01"/>
{arms}
      </body>
{legs}
    </body>'''
    return f'''<mujoco model="o5_humanoid">
  <compiler angle="radian" inertiafromgeom="auto" autolimits="true"/>
  <option timestep="{timestep}" integrator="implicitfast" cone="pyramidal" iterations="30" ls_iterations="12"/>
  <statistic center="0 0 0.9" extent="2"/>
  <asset>{extra_assets}</asset>
  <worldbody>
{world_xml}
    {body}
  </worldbody>
  <actuator>
    {chr(10).join("    " + a for a in actuators)}
  </actuator>
  <sensor>
    <framequat name="pelvis_quat" objtype="body" objname="pelvis"/>
    <gyro name="pelvis_gyro" site="head_cam"/>
  </sensor>
</mujoco>'''


def custom_body(project) -> tuple[str, str]:
    """The user's own robot: ``references/humanoid_body.xml`` in the project, one ``<body name="pelvis">`` with a freejoint and
    a ``<site name="head_cam">`` and every joint in ``JOINTS`` under its bundled name (the walk skill drives them). Returns ``(body_xml, note)``; ``body_xml`` is
    empty when the user has none, and then ``note`` says why a file that exists could not be used."""
    import xml.etree.ElementTree as ET
    from pathlib import Path
    ref = getattr(project, "references_dir", None)
    path = Path(ref) / "humanoid_body.xml" if ref else None
    if not path or not path.is_file():
        return "", ""
    text = path.read_text(encoding="utf-8")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        return "", f"references/humanoid_body.xml is not valid XML ({exc}); the bundled humanoid was used."
    if root.tag != "body" or root.get("name") != "pelvis" or root.find("freejoint") is None:
        return "", 'references/humanoid_body.xml must be one <body name="pelvis"> containing a <freejoint>; the bundled humanoid was used.'
    have = {j.get("name") for j in root.iter("joint")}
    if not any(x.get("name") == "head_cam" for x in root.iter("site")):
        return "", 'references/humanoid_body.xml needs a <site name="head_cam"> (the balance sensor sits there); the bundled humanoid was used.'
    missing = [j for j in JOINTS if j not in have]
    if missing:
        return "", f"references/humanoid_body.xml lacks joints {', '.join(missing)}; the bundled humanoid was used."
    return text, "Using your robot body from references/humanoid_body.xml."
