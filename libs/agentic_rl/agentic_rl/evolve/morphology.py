"""Procedural MuJoCo creature morphology generation and physics simulation.

Allows body-brain co-evolution: compiles parameterized genomes into valid,
self-contained MuJoCo MJCF XML models and measures physical performance (distance,
energy, stability) under MuJoCo physics.
"""
from __future__ import annotations

import math
from typing import Any, Callable, Sequence
import numpy as np


class MorphologyGenome:
    """Parameterized morphology genome for a multi-limbed creature."""

    def __init__(
        self,
        trunk_length: float = 0.5,
        trunk_radius: float = 0.1,
        num_limbs: int = 2,
        limb_length_1: float = 0.3,
        limb_length_2: float = 0.3,
        limb_radius: float = 0.04,
        joint_range: float = 1.0,
        joint_damping: float = 0.5,
        gear: float = 25.0,
    ) -> None:
        self.trunk_length = float(trunk_length)
        self.trunk_radius = float(trunk_radius)
        self.num_limbs = int(max(2, min(6, num_limbs)))
        self.limb_length_1 = float(limb_length_1)
        self.limb_length_2 = float(limb_length_2)
        self.limb_radius = float(limb_radius)
        self.joint_range = float(joint_range)
        self.joint_damping = float(joint_damping)
        self.gear = float(gear)

    @classmethod
    def get_bounds(cls) -> tuple[np.ndarray, np.ndarray]:
        """Lower and upper bounds for flat vector optimization."""
        low = np.array([0.2, 0.05, 2.0, 0.15, 0.15, 0.02, 0.3, 0.05, 10.0], dtype=np.float64)
        high = np.array([1.0, 0.20, 6.0, 0.60, 0.60, 0.08, 1.5, 2.00, 60.0], dtype=np.float64)
        return low, high

    @classmethod
    def from_vector(cls, vec: Sequence[float]) -> MorphologyGenome:
        v = np.asarray(vec, dtype=np.float64)
        return cls(
            trunk_length=v[0],
            trunk_radius=v[1],
            num_limbs=int(round(v[2])),
            limb_length_1=v[3],
            limb_length_2=v[4],
            limb_radius=v[5],
            joint_range=v[6],
            joint_damping=v[7],
            gear=v[8],
        )

    def to_vector(self) -> np.ndarray:
        return np.array([
            self.trunk_length,
            self.trunk_radius,
            float(self.num_limbs),
            self.limb_length_1,
            self.limb_length_2,
            self.limb_radius,
            self.joint_range,
            self.joint_damping,
            self.gear,
        ], dtype=np.float64)

    def to_mjcf(self, model_name: str = "evolved_creature") -> str:
        """Compile genome into a valid, standalone MuJoCo MJCF XML model."""
        total_leg_len = self.limb_length_1 + self.limb_length_2
        spawn_height = total_leg_len + self.trunk_radius + 0.1

        limbs_xml = []
        actuators_xml = []

        # Position limbs symmetrically along the torso
        xs = np.linspace(-self.trunk_length * 0.4, self.trunk_length * 0.4, (self.num_limbs + 1) // 2)

        limb_idx = 0
        for i, x in enumerate(xs):
            # Left limb
            if limb_idx < self.num_limbs:
                l_name = f"limb_{limb_idx}"
                j1_name = f"joint_hip_{limb_idx}"
                j2_name = f"joint_knee_{limb_idx}"
                limbs_xml.append(f"""
        <body name="{l_name}_upper" pos="{x:.3f} {self.trunk_radius + 0.02:.3f} 0">
          <joint name="{j1_name}" type="hinge" axis="0 1 0" range="{-self.joint_range:.2f} {self.joint_range:.2f}" damping="{self.joint_damping:.3f}"/>
          <geom type="capsule" fromto="0 0 0 0 0 {-self.limb_length_1:.3f}" size="{self.limb_radius:.3f}" density="800"/>
          <body name="{l_name}_lower" pos="0 0 {-self.limb_length_1:.3f}">
            <joint name="{j2_name}" type="hinge" axis="0 1 0" range="{-self.joint_range:.2f} 0.1" damping="{self.joint_damping:.3f}"/>
            <geom type="capsule" fromto="0 0 0 0 0 {-self.limb_length_2:.3f}" size="{self.limb_radius * 0.85:.3f}" density="800"/>
          </body>
        </body>""")
                actuators_xml.append(f'<motor name="motor_{j1_name}" joint="{j1_name}" gear="{self.gear:.1f}" ctrllimited="true" ctrlrange="-1 1"/>')
                actuators_xml.append(f'<motor name="motor_{j2_name}" joint="{j2_name}" gear="{self.gear:.1f}" ctrllimited="true" ctrlrange="-1 1"/>')
                limb_idx += 1

            # Right limb
            if limb_idx < self.num_limbs:
                r_name = f"limb_{limb_idx}"
                j1_name = f"joint_hip_{limb_idx}"
                j2_name = f"joint_knee_{limb_idx}"
                limbs_xml.append(f"""
        <body name="{r_name}_upper" pos="{x:.3f} {-self.trunk_radius - 0.02:.3f} 0">
          <joint name="{j1_name}" type="hinge" axis="0 1 0" range="{-self.joint_range:.2f} {self.joint_range:.2f}" damping="{self.joint_damping:.3f}"/>
          <geom type="capsule" fromto="0 0 0 0 0 {-self.limb_length_1:.3f}" size="{self.limb_radius:.3f}" density="800"/>
          <body name="{r_name}_lower" pos="0 0 {-self.limb_length_1:.3f}">
            <joint name="{j2_name}" type="hinge" axis="0 1 0" range="{-self.joint_range:.2f} 0.1" damping="{self.joint_damping:.3f}"/>
            <geom type="capsule" fromto="0 0 0 0 0 {-self.limb_length_2:.3f}" size="{self.limb_radius * 0.85:.3f}" density="800"/>
          </body>
        </body>""")
                actuators_xml.append(f'<motor name="motor_{j1_name}" joint="{j1_name}" gear="{self.gear:.1f}" ctrllimited="true" ctrlrange="-1 1"/>')
                actuators_xml.append(f'<motor name="motor_{j2_name}" joint="{j2_name}" gear="{self.gear:.1f}" ctrllimited="true" ctrlrange="-1 1"/>')
                limb_idx += 1

        limbs_str = "\n".join(limbs_xml)
        actuators_str = "\n    ".join(actuators_xml)

        xml = f"""<mujoco model="{model_name}">
  <compiler angle="radian"/>
  <option timestep="0.01" gravity="0 0 -9.81" integrator="implicitfast"/>
  <default>
    <geom contype="1" conaffinity="1" friction="1.2 0.1 0.1"/>
  </default>
  <worldbody>
    <geom name="floor" type="plane" size="50 10 0.1" pos="0 0 0"/>
    <body name="torso" pos="0 0 {spawn_height:.3f}">
      <joint name="root" type="free"/>
      <geom type="capsule" fromto="{-self.trunk_length*0.5:.3f} 0 0 {self.trunk_length*0.5:.3f} 0 0" size="{self.trunk_radius:.3f}" density="1000"/>
{limbs_str}
    </body>
  </worldbody>
  <actuator>
    {actuators_str}
  </actuator>
</mujoco>"""
        return xml


def evaluate_creature_locomotion(
    genome: MorphologyGenome,
    steps: int = 400,
    controller_frequency: float = 2.0,
) -> dict[str, float]:
    """Evaluate a creature morphology under a standard oscillatory CPG pattern in MuJoCo.

    Returns metrics:
      - fitness: forward distance traveled minus energy cost
      - distance: net forward displacement along x
      - energy: sum of squared torques
      - survived_steps: number of steps before torso hit ground
      - mass: total body mass
    """
    try:
        import mujoco
    except ImportError as exc:
        raise RuntimeError("MuJoCo is required for physics evaluation") from exc

    xml = genome.to_mjcf("eval_creature")
    model = mujoco.MjModel.from_xml_string(xml)
    data = mujoco.MjData(model)

    num_actuators = model.nu
    total_energy = 0.0
    initial_x = float(data.qpos[0])
    survived_steps = 0

    # Fall threshold: torso height drops below half leg length
    min_height = (genome.limb_length_1 + genome.limb_length_2) * 0.3

    for step in range(steps):
        t = step * model.opt.timestep
        # Central Pattern Generator (CPG) sinusoidal gait
        for a_idx in range(num_actuators):
            phase = (a_idx % 2) * math.pi
            ctrl = math.sin(2.0 * math.pi * controller_frequency * t + phase)
            data.ctrl[a_idx] = ctrl
            total_energy += ctrl ** 2

        mujoco.mj_step(model, data)
        survived_steps += 1

        torso_z = float(data.qpos[2])
        if torso_z < min_height:
            break

    final_x = float(data.qpos[0])
    distance = max(0.0, final_x - initial_x)
    norm_energy = total_energy / max(1, steps)

    fitness = distance * 10.0 + (survived_steps / steps) * 2.0 - 0.01 * norm_energy

    # Total mass of model
    total_mass = float(np.sum(model.body_mass))

    return {
        "fitness": float(fitness),
        "distance": float(distance),
        "energy": float(norm_energy),
        "survived_steps": float(survived_steps),
        "mass": float(total_mass),
        "num_limbs": float(genome.num_limbs),
    }


__all__ = ["MorphologyGenome", "evaluate_creature_locomotion"]
