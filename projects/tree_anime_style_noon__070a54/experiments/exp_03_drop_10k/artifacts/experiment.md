# Visual Physics Simulation: 10,000 Volleyball ('Bolly Balls') Rain

## 1. Executive Summary
This simulation executes a torrential physical rain of **10,000 anime volleyballs** dropping dynamically across the **Midsummer Knoll** environment.
The vantage point is captured strictly from the hero camera (**`Camera_Cinematic_Main`**), preserving the iconic anime tree silhouette, soaring cumulus clouds, and grassy knoll.

## 2. Key Physical Dynamics & Collision Pipeline
- **Ball Count:** 10,000 rigid body / Newtonian particle spheres.
- **Physical Specifications:**
  - Diameter: ~22.0 cm (real-world volleyball regulation scale).
  - Mass: 0.26 kg.
  - Bounciness (Elasticity): Size deflection with 0.38 - 0.45 damping coefficient.
  - Rotational Dynamics: 6-DOF dynamic angular momentum with tumbling torque upon impact.
- **Obstacle Colliders (12 bodies):**
  - **Tree Canopy:** 7 volumetric leaf clumps act as bouncy cushions, scattering balls outwards and down through branches.
  - **Hero Tree Trunk:** Solid wood collider deflecting incoming balls.
  - **Grassy Knoll Terrain:** Sloped organic collider allowing thousands of balls to cascade and roll down towards the camera.
  - **Park Props:** Limestone anchor boulder, weathered bench, and boater hat with crimson ribbon deflect ricocheting balls.

## 3. Timeline & Milestone Breakdown
- **Frames 1–20 (0.0s – 0.8s):** The serene summer sky begins to fill with thousands of colorful volleyballs cascading from the clouds.
- **Frames 21–50 (0.8s – 2.1s):** First wave impacts the tree canopy! Balls bounce energetically off the billowy foliage clumps and rain onto the knoll crest.
- **Frames 51–85 (2.1s – 3.5s):** Peak downpour! Thousands of volleyballs strike simultaneously, ricocheting in all directions, bouncing off the bench and boulder.
- **Frames 86–120 (3.5s – 5.0s):** Rain ceases as the massive avalanche of balls rolls down the hillside slope towards the foreground camera view.

## 4. Generated Artifacts
- **Video:** `bolly_balls_rain_10k.mp4` (120 frames @ 24 fps, 5.0s)
- **Scene Blend:** `bolly_balls_rain_baked.blend`
- **Milestone Stills:**
  - `preview_frame_001.png`
  - `preview_frame_030.png`
  - `preview_frame_060.png`
  - `preview_frame_090.png`
  - `preview_frame_120.png`
