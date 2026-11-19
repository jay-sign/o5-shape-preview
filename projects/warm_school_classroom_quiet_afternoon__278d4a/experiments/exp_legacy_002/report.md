# High-Fidelity Simulation Report: Classroom Rotation & Rigid-Body Physics

## Executive Summary
This experiment demonstrates the **High-Fidelity Simulation Showcase** (Demo 1):
A calm, ordinary classroom environment (Class 3-B) transitions into dramatic rigid-body tumble chaos.
The camera remains fixed in its world transform while the entire classroom room shell rotates around its lengthwise axis across 3 complete revolutions (600 frames at 24 fps, 25.0 seconds).

All desks, chairs, books, posters, chalkboard accessories, and loose student stationery are simulated as dynamic rigid bodies subject to gravitational acceleration and multi-body contact collisions.

## Key Simulation Telemetry
- **Total Scene Objects:** 1,544 objects
- **Active Rigid Bodies:** 773 dynamic collision participants
- **Rotation Timeline:** 600 frames at 24 fps (25.0 seconds total)
- **Pivot Vector:** (0.0, 0.0, 1.60m)
- **Rotation Revolutions:** 3 complete turns
- **Engine:** Blender 5.0 native physics (py)
- **Render Fidelity:** Cycles ray tracing with motion blur and AgX color grading

## Kinematic Phases
1. **Settling Baseline (Frames 1–35):** Objects settle into natural contact with desk surfaces and parquet flooring under gravity ( = -9.81\text{ m/s}^2$).
2. **Angular Acceleration (Frames 36–108):** The room shell begins rotating around its lengthwise axis, initiating frictional slip for loose books and stationery.
3. **Sustained Chaotic Tumble (Frames 108–504):** Desks, chairs, and books tumble across walls, ceiling, and windows in continuous dynamic collisions.
4. **Deceleration & Settle (Frames 504–600):** Angular velocity tapers to zero, allowing loose debris to settle into a new resting aftermath configuration.

## Deliverables & Visual Artifacts
- classroom_spin.mp4: High-resolution Cycles simulation video (25.0s, 600 frames @ 24 fps, 26.2 MB)
- classroom_spin.blend: Fully baked point cache simulation file (23.1 MB)
- classroom_spin.glb: Interactive 3D glTF model export for web inspection
- Keyframe Review Stills: Frames 35, 108, 300, 504, and 600
