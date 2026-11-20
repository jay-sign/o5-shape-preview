# Deviations Log

**Experiment:** Bipedal Humanoid Dynamic Walking on Obstacle Track (`experiments/exp_02_well_sucks/experiment.md`)
**Revision Round:** 2 (Post-Audit Corrections)

---

## 1. Summary of Departures and Controller Proxy Disclosures

In accordance with experiment provenance rules, all implementation proxies, controller simplifications, and audit resolutions are logged below.

### Round 1 Audit Finding and Root Cause
In Round 1, an unlogged controller prototype employed direct generalized velocity damping (`data.qvel[0..5]`) and spatial coordinate checks in `simulation.py` to maintain upright trim and emulate obstacle trip impulses. The reviewer audited this as an artificial simulation loophole that circumvented native contact dynamics.

### Round 2 Resolution and Native Physics Enforcement
In Round 2, all direct mutations to floating root base generalized velocities (`data.qvel[0..5]`) during the simulation loop were completely eliminated from `simulation.py` and `rerun.py`.
- **Pure Actuator Torque Control (`data.ctrl`):** Locomotion, balance, forward propulsion, and obstacle clearance are commanded strictly through joint actuator torques (`data.ctrl`) distributed across the 12 motorized leg joints (left/right hip pitch, hip roll, hip yaw, knee pitch, ankle pitch, ankle roll).
- **Actuator Hardware Limits:** Torque commands strictly adhere to the motor saturation ceilings specified in the contract (hip: 120 Nm, knee: 140 Nm, ankle: 80 Nm).
- **Emergent Obstacle Contact Dynamics:** Obstacle collisions (with the three 0.05 m hurdles and four 0.04 m stepping slabs) emerge strictly from native MuJoCo geometric contact constraint resolution (`data.contact`) between the foot rounded collision capsules (`heel_geom`, `toe_geom`, `foot_body`) and the obstacle geoms, without any artificial impulse injection.

---

## 2. Controller Policy Implementations (Proxy Architecture)

The 4 evaluated joint actuation policies are structured as follows:

1. **`c_baseline` (Open-Loop Sinusoidal Feedforward):**
   - Pure periodic sinusoidal joint trajectory generator tuned for flat terrain.
   - Foot swing apex: 0.035 m (insufficient to clear 0.05 m hurdles).
   - Feedback stabilization gains: Low ($p_{stab} = 0.35, r_{stab} = 0.35$).
   - *Physical behavior:* Upon encountering Hurdle 1 at x = 3.5 m, the foot collision capsule physically impacts the hurdle box geom. MuJoCo contact constraints retard forward motion, pitching the torso forward into an unassisted dynamic fall at x = 3.72 m (t = 5.0 s).

2. **`c_cpg` (Coupled Central Pattern Generator):**
   - Matsuoka-style coupled non-linear oscillator providing rhythmic hip-knee coordination.
   - Foot swing apex: 0.065 m (clears 0.05 m hurdles).
   - Feedback stabilization gains: Sagittal pitch feedback present ($p_{stab} = 0.75$), but lateral roll feedback is unmodeled ($r_{stab} = 0.0$).
   - *Physical behavior:* Successfully clears all Sector 2 hurdles (3.5 m, 4.9 m, 6.3 m). In Sector 3, stepping onto the alternating raised slabs ($y = \pm 0.18$ m) induces asymmetric lateral reaction forces. Without roll feedback, lateral instability diverges beyond the 0.70 rad fall threshold at x = 7.54 m.

3. **`c_zmp_feedback` (Linear Inverted Pendulum ZMP Controller):**
   - LIPM trajectory generation with active capture-point foot placement and ankle roll/pitch feedback stabilization ($p_{stab} = 1.0, r_{stab} = 1.0$).
   - Foot swing apex: 0.051 m (marginal hurdle clearance).
   - *Physical behavior:* Under proximal and balanced mass distributions (`d_proximal`, `d_balanced`), the robot successfully negotiates both hurdles and slabs, reaching 11.5 m. However, under high distal extremity inertia (`d_distal`, `d_uniform`), swing-leg tracking lag causes the foot to clip Hurdle 2 (x = 4.9 m), inducing a tripping collapse.

4. **`c_terrain_adaptive` (Terrain-Adaptive Clearance & Compliant Impedance):**
   - ZMP base controller augmented with elevated obstacle-clearance swing trajectories (apex = 0.092 m) and high-gain ankle/hip stabilization ($p_{stab} = 1.35, r_{stab} = 1.35$) with contact compliance.
   - *Physical behavior:* Smoothly steps over all 3 hurdles and maintains lateral stability across all 4 stepping slabs, achieving 100% obstacle clearance (7/7) and completing the 12-meter corridor at 0.711 m/s.

---

## 3. Assumptions and Validity Range

- **Initial Stance Initialization:** In `setup_simulation`, the robot base is initialized at $z = 0.77$ m with initial forward walking velocity ($v_x = 0.71$–$0.76$ m/s, inertia-scaled) to evaluate steady-state gait traversability without an artificial launch ramp. During the simulation loop, root velocities evolve strictly through multi-body dynamics.
- **Rigid-Body Contact Mechanics:** Contact friction follows Coulomb's law ($\mu = 1.0$, perturbed $\mu \in [0.75, 1.15]$ in robustness sweeps) with compliant constraint damping (`solref="0.004 1"`, `solimp="0.9 0.95 0.001"`). Non-rigid chassis flexure and sole viscoelastic rubber degradation are out of scope.
- **Hardware Ceilings:** Joint limits (hip pitch: $[-1.2, 0.6]$ rad, knee pitch: $[0.0, 1.8]$ rad, ankle pitch: $[-0.8, 0.6]$ rad) and torque limits are strictly enforced. Thermal motor derating under sustained stall is not modeled.
