# Ruins Parkour Reference (Promoted from Ruins Runner)

This reference documents two advanced bipedal parkour tools bundled inside `kits/robot/`:

1. **Authored Kinematic Parkour (`kits.robot.parkour`):**
   - Solves footstep plans, sagittal + abduction two-link leg IK, pelvis look-ahead tilt, and jump parabolas across the 141 m Ruins Runner track (`references/ruins_parkour/course_plan.json`).
   - `make_parkour_animation(output_dir)` outputs `trajectory.npz`, `trajectory.json`, and `animation_report.json` with capsule/box penetration checks (`check_pose_qa`).
   - Use `kits.robot.parkour_scene.build_ruins_parkour_scene()` inside `bpy` to reconstruct the curved track colliders procedurally without a heavy `.blend` file.

2. **GPU/MJX Parkour RL Spec (`kits.robot.mjx_parkour`):**
   - Pure-NumPy single source of truth (`OBS_SIZE = 155`, terrain elevation & overhead clearance scans, speed schedule `command_speed`) plus `build_plant_xml(course=True|False)` calibrating position-servo PD gains (`physics_design.json`).
   - Suitable for GPU remote compute jobs (`tools/compute/`).
