# Experiment: Physically Driven Classroom Roll & Zero-G Tumble Dynamics

## 1. Executive Summary & Objective
This experiment implements the **High-Fidelity Simulation Showcase** (Demo 1):
A calm, ordinary classroom environment (Class 3-B) transitions into dramatic rigid-body tumble chaos. 
The camera remains fixed in its world transform while the entire classroom room shell rotates around its lengthwise axis across 3 complete revolutions.
All desks, chairs, books, posters, chalkboard accessories, and loose student stationery are simulated as dynamic rigid bodies subject to gravitational acceleration and contact collisions.

## 2. Physical & Simulation Setup
- **Source World:** scene.blend (Golden Hour Japanese Classroom)
- **Engine:** Blender 5.0 native Bullet Rigid Body Physics (py)
- **Pivot Vector:** Lengthwise centerline at (0.0, 0.0, 1.60m)
- **Duration & Frame Count:** 600 frames at 24.0 fps (25.0 seconds total)
- **Kinematic Timeline:**
  - Frames 1 – 35: Initial settling under Earth gravity (g = -9.81 m/s²)
  - Frames 36 – 108: Room shell angular acceleration phase
  - Frames 108 – 504: Sustained continuous tumbling & chaotic multi-body collisions
  - Frames 504 – 576: Angular deceleration phase
  - Frames 576 – 600: Settle tail into final resting aftermath configuration
- **Rigid Body Entities:**
  - 1,544 total scene objects
  - 773 active rigid body collision participants
  - Passive kinematic container hull: Floor, 4 perimeter walls, ceiling, window sills

## 3. Deliverables & Verification Artifacts
- classroom_spin.mp4: High-resolution Cycles simulation video (25.0s, 600 frames @ 24 fps, 26.2 MB)
- classroom_spin.blend: Fully baked point cache simulation file (23.1 MB)
- classroom_spin.glb: Interactive 3D glTF model export for webview inspection
- Keyframe review stills:
  - rame_035_settled.png: Opening settled baseline pose
  - rame_108_accel.png: Acceleration onset and initial prop slide
  - rame_300_midspin.png: Mid-rotation tumble and airborne collision spectacle
  - rame_504_decel.png: Deceleration phase
  - rame_600_aftermath.png: Final settled aftermath resting configuration
