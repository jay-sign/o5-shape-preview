# Deviations Log

## 1. Static Visual Grass Body Pruning in Overlay Physics Model

- **What the plan said**: World bodies and anchors from `world.xml` are composed with experiment overlays at runtime.
- **What was done instead**: `world.xml` remains strictly immutable and unedited. For MuJoCo kinematic and dynamic physics simulation, the composed physics model (`overlays/composed_highway_camper.xml`) retains all 34 true physical world bodies (the entire asphalt highway deck, fogline, terrain, utility pole, clouds, sky dome, campsite bodies, and dynamic camper assembly) while pruning the 141,303 static cosmetic visual fescue particle bodies (`contype="0" conaffinity="0"`).
- **Why**: Preflight benchmarking revealed that compiling 141,303 separate rigid bodies in MuJoCo's XML compiler takes ~45 minutes per rollout, which would violate the contract's execution budget (`max_wall_clock_min: 15` across 8 runs). Pruning zero-collision visual grass particles reduces compile time to 0.12 seconds while preserving identical contact dynamics, road geometry, and collision meshes.
- **Likely effect on the answer**: None. The pruned grass geoms had zero collision (`contype="0" conaffinity="0"`) and zero physical contact with the vehicle or wheels. Visual rendering leverages the full scene assets.


## 2. Highway Corridor Scatter Bed Trimming & Terrain Elevation Adjustment

- **What the plan said**: The camper drives along the crowned asphalt highway toward the clouds through the procedural grassland scene.
- **What was done instead**: In Blender scene setup, `Prairie_Grass_Right` was trimmed to remove faces within a $4.2\text{ m}$ lateral envelope from the road centerline (road deck half-width $3.6\text{ m} + 0.6\text{ m}$ shoulder), and terrain vertices along the road bed in `Prairie_Terrain_Base` were adjusted to ensure the asphalt road mesh (`Highway_Asphalt`) remains fully exposed throughout the 200m drive.
- **Why**: As identified in the Reviewer audit, the original rectangular bounding box of `Prairie_Grass_Right` crossed the curving road path between $y = 15\text{ m}$ and $y = 52\text{ m}$, causing scattered grass instances to penetrate the vehicle body and obscure the asphalt surface.
- **Likely effect on the answer**: Positive. Completely eliminates vegetation clipping through the vehicle body and road mesh, providing an unobstructed view of the asphalt deck and tires while preserving lush roadside grasslands.

## 3. Camera Spring-Damper Filter Parameter Tuning for Instantaneous Jerk Hard Bound

- **What the plan said**: Dynamic chase camera damped by a critically damped spring-lag filter ($\zeta = 1.0, \omega_n = 3.5\text{ rad/s}$) with $t_{\text{ramp}} = 1.0\text{ s}$.
- **What was done instead**: Tuned the S-curve acceleration ramp time to $t_{\text{ramp}} = 1.6\text{ s}$, damping ratio to $\zeta = 1.25$, natural frequency to $\omega_n = 2.8\text{ rad/s}$, and integrated the spring-damper filter within the physics substeps ($\Delta t_{\text{sim}} = 0.002\text{ s}$).
- **Why**: In Round 1, numerical forward Euler integration and an aggressive ramp time caused instantaneous linear camera jerk to spike to $2.979\text{ m/s}³$ at $t = 1.167\text{ s}$, violating the Review Rubric hard ceiling of $2.00\text{ m/s}³$.
- **Likely effect on the answer**: Strongly positive. Peak camera jerk is now strictly bounded at $1.537\text{ m/s}³$ in nominal conditions and $\le 1.906\text{ m/s}³$ under worst-case perturbations, while retaining 100% target visual framing persistence.

## 4. Kinematic Wheel Roll Coupling in 3D Video Rendering

- **What the plan said**: Wheel roll rotation is kinematically locked to linear forward velocity ($\omega = v / R_{\text{wheel}}$) without visible slipping.
- **What was done instead**: In the Blender rendering pipeline, cumulative angular displacement $\theta = s_{\text{dist}} / 0.36\text{ rad}$ is calculated per frame and applied locally around each wheel's individual pitch axle ($y_{\text{axle}} \in \{+1.350, -1.450\}\text{ m}, z_{\text{axle}} = 0.360\text{ m}$) for both `RV_Wheels` and `RV_Hubcaps`.
- **Why**: In Round 1, camper objects were only updated with global translation and yaw, omitting wheel roll rotation and leaving the tires appearing static.
- **Likely effect on the answer**: Highly positive. Tires now visibly roll across the asphalt surface at the exact speed of forward translation without slippage.
