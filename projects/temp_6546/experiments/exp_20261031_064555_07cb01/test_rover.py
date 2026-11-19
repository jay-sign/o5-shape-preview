import mujoco
import numpy as np

theta = np.deg2rad(24.0)
L = 15.0
W = 4.5
T = 0.2
cx = (L / 2.0) * np.cos(theta)
cz = (L / 2.0) * np.sin(theta)

xml = f"""<mujoco model="rover_slope">
  <compiler angle="radian" coordinate="local" autolimits="true"/>
  <option integrator="RK4" timestep="0.002" gravity="0 0 -9.81" cone="elliptic" iterations="50"/>
  
  <default>
    <geom condim="4" solref="0.004 1" solimp="0.9 0.95 0.001"/>
  </default>

  <worldbody>
    <geom name="floor" type="plane" size="50 50 0.1" rgba="0.2 0.2 0.25 1" friction="0.8 0.005 0.0001"/>
    
    <!-- Ramp -->
    <body name="slope_ramp" pos="{cx} 0 {cz}" euler="0 {-theta} 0">
      <geom name="ramp_geom" type="box" size="{L/2} {W/2} {T/2}" rgba="0.35 0.38 0.35 1" friction="0.8 0.005 0.0001"/>
      <site name="base_site" pos="{-L/2} 0 {T/2}"/>
      <site name="summit_site" pos="{L/2} 0 {T/2}"/>
    </body>

    <!-- Summit platform -->
    <body name="summit_platform" pos="{L * np.cos(theta) + 2.0} 0 {L * np.sin(theta)}" euler="0 0 0">
      <geom name="summit_geom" type="box" size="2.0 {W/2} {T/2}" rgba="0.4 0.45 0.4 1" friction="0.8 0.005 0.0001"/>
    </body>

    <!-- Rover: spawned at s = 1.0 m along slope -->
    <body name="rover_chassis" pos="{1.0*np.cos(theta)} 0 {1.0*np.sin(theta) + T/2 + 0.22}" euler="0 {-theta} 0">
      <freejoint name="rover_freejoint"/>
      <inertial pos="0 0 0" mass="36.0" diaginertia="1.8 3.2 3.8"/>
      <geom name="chassis_body" type="box" size="0.45 0.30 0.12" rgba="0.2 0.3 0.45 1"/>
      <geom name="chassis_top" type="box" size="0.30 0.22 0.08" pos="0 0 0.15" rgba="0.25 0.35 0.5 1"/>

      <!-- Front Left -->
      <body name="arm_FL" pos="0.475 0.39 -0.05">
        <joint name="joint_arm_FL" type="hinge" axis="0 1 0" range="-0.15 0.15" stiffness="600" damping="40"/>
        <inertial pos="0 0 0" mass="0.5" diaginertia="0.01 0.01 0.01"/>
        <body name="wheel_FL" pos="0 0 0">
          <joint name="joint_wheel_FL" type="hinge" axis="0 1 0" damping="0.05"/>
          <geom name="geom_wheel_FL" type="cylinder" size="0.18 0.05" euler="1.5708 0 0" rgba="0.1 0.1 0.12 1" mass="3.5" friction="0.1 0.005 0.0001"/>
        </body>
      </body>

      <!-- Front Right -->
      <body name="arm_FR" pos="0.475 -0.39 -0.05">
        <joint name="joint_arm_FR" type="hinge" axis="0 1 0" range="-0.15 0.15" stiffness="600" damping="40"/>
        <inertial pos="0 0 0" mass="0.5" diaginertia="0.01 0.01 0.01"/>
        <body name="wheel_FR" pos="0 0 0">
          <joint name="joint_wheel_FR" type="hinge" axis="0 1 0" damping="0.05"/>
          <geom name="geom_wheel_FR" type="cylinder" size="0.18 0.05" euler="1.5708 0 0" rgba="0.1 0.1 0.12 1" mass="3.5" friction="0.1 0.005 0.0001"/>
        </body>
      </body>

      <!-- Rear Left -->
      <body name="arm_RL" pos="-0.475 0.39 -0.05">
        <joint name="joint_arm_RL" type="hinge" axis="0 1 0" range="-0.15 0.15" stiffness="600" damping="40"/>
        <inertial pos="0 0 0" mass="0.5" diaginertia="0.01 0.01 0.01"/>
        <body name="wheel_RL" pos="0 0 0">
          <joint name="joint_wheel_RL" type="hinge" axis="0 1 0" damping="0.05"/>
          <geom name="geom_wheel_RL" type="cylinder" size="0.18 0.05" euler="1.5708 0 0" rgba="0.1 0.1 0.12 1" mass="3.5" friction="0.1 0.005 0.0001"/>
        </body>
      </body>

      <!-- Rear Right -->
      <body name="arm_RR" pos="-0.475 -0.39 -0.05">
        <joint name="joint_arm_RR" type="hinge" axis="0 1 0" range="-0.15 0.15" stiffness="600" damping="40"/>
        <inertial pos="0 0 0" mass="0.5" diaginertia="0.01 0.01 0.01"/>
        <body name="wheel_RR" pos="0 0 0">
          <joint name="joint_wheel_RR" type="hinge" axis="0 1 0" damping="0.05"/>
          <geom name="geom_wheel_RR" type="cylinder" size="0.18 0.05" euler="1.5708 0 0" rgba="0.1 0.1 0.12 1" mass="3.5" friction="0.1 0.005 0.0001"/>
        </body>
      </body>
    </body>
  </worldbody>

  <actuator>
    <motor name="motor_FL" joint="joint_wheel_FL" gear="1" ctrllimited="true" ctrlrange="-45 45"/>
    <motor name="motor_FR" joint="joint_wheel_FR" gear="1" ctrllimited="true" ctrlrange="-45 45"/>
    <motor name="motor_RL" joint="joint_wheel_RL" gear="1" ctrllimited="true" ctrlrange="-45 45"/>
    <motor name="motor_RR" joint="joint_wheel_RR" gear="1" ctrllimited="true" ctrlrange="-45 45"/>
  </actuator>
</mujoco>
"""

m = mujoco.MjModel.from_xml_string(xml)
d = mujoco.MjData(m)
mujoco.mj_forward(m, d)
for name in ["geom_wheel_FL", "geom_wheel_FR", "geom_wheel_RL", "geom_wheel_RR"]:
    gid = m.geom(name).id
    print(name, "xpos:", np.round(d.geom_xpos[gid], 3))

# Let's test stepping with forward torque
for t in range(500):
    # Velocity PI controller or torque target
    d.ctrl[:] = [30.0, 30.0, 30.0, 30.0]
    mujoco.mj_step(m, d)

print(f"After 1.0s: chassis pos={np.round(d.qpos[:3], 3)}, vel={np.round(d.qvel[:3], 3)}")
print("w_FL, FR, RL, RR:", np.round([d.joint("joint_wheel_FL").qvel[0],
                                     d.joint("joint_wheel_FR").qvel[0],
                                     d.joint("joint_wheel_RL").qvel[0],
                                     d.joint("joint_wheel_RR").qvel[0]], 2))
