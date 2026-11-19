# Subterranean Vault: 15-Second Ping Pong Blast & Settling Simulation

## Executive Summary
This upgraded 15-second simulation addresses all user feedback:
1. **Grounded Millstone Wheel**: The massive ancient stone wheel (`GEO_Tirhaz_Millstone`) is lowered from its floating altitude down to $z = 0.3200\text{m}$, seating its lowest edge directly onto the carved stone floor ($z = -0.4005\text{m}$). It now acts as a firmly grounded physical bulwark.
2. **Dense Multi-Color Ball Volume**: Upgraded from 420 spheres to **2314 multi-colored ping pong balls**, completely packing the left archway (Portal A) from floor to gothic arch peak and extending deep into the tunnel.
3. **Full 15-Second Timeline (360 frames @ 24 fps)**: Extended from 3.0s (72 frames) to **15.0 seconds (360 frames)**. Instead of cutting off abruptly during the blast, the sequence captures:
   - **Pre-blast equilibrium (0-1.0s)**: Packed colorful portal and grounded millstone.
   - **Explosive Detonation (1.0-1.8s)**: High-velocity eruption wave ($v_y = -3.2 \text{ to } -7.2\text{ m/s}$).
   - **Airborne Ballistic Plume & Millstone Ricochets (1.8-4.0s)**: Fountain arcs and deflection off the grounded wheel.
   - **Cavern Inundation (4.0-8.0s)**: Bouncing across the warm glowing hearth of Portal B and sweeping into the right gallery arcade.
   - **Secondary Rebounds & Rolling Scatter (8.0-12.0s)**: High-elasticity decay into rolling physics.
   - **Tranquil Settled Aftermath (12.0-15.0s)**: Smooth rolling deceleration and natural dispersion across the vault floor, resting naturally for multiple seconds before ending ("dont stop quick").

## Physical Parameters & Trajectory Telemetry
- **Ball Count**: 2314 individual spheres.
- **Ball Diameter**: $0.104\text{m}$ (radius $r = 0.052\text{m}$).
- **Vibrant Color Palette**: 10 distinct neon and high-contrast tones (Neon Hot Pink, Vivid Magenta, Coral Pink, Peach Pink, Electric Cyan, Bright Golden Yellow, Neon Lime, Ping Pong White, Neon Orange, Electric Violet).
- **Millstone Wheel Obstacle**: Cylindrical disc collider ($R = 0.72\text{m}$, $Z \in [-0.41, 1.05]\text{m}$) at $X = -0.95\text{m}, Y = -0.45\text{m}$.
- **Cavern Floor Restitution**: $e = 0.85 - 0.89$, tangential friction $= 0.94$, rolling resistance damping $= 0.965$.
- **Camera Profile**: `CAM_Main_Viewpoint` at $(0.05, -5.35, 1.25)$, $23.5\text{mm}$ wide lens, locking all three subterranean portals in a single grand perspective.

## Deliverables
- **Master Video**: `ping_pong_tunnel_blast.mp4` (15.00s, 360 frames @ 24 fps, H.264, +faststart)
- **Preview Video**: `simulation_preview.mp4`
- **Baked 3D Physics Project**: `scene_simulation.blend`
- **Milestone Cards**:
  - `milestone_01_packed_tunnel.png` (Frame 1, 0.0s: Packed tunnel & grounded millstone)
  - `milestone_02_blast_onset.png` (Frame 36, 1.5s: Blast eruption burst)
  - `milestone_03_cavern_fountain.png` (Frame 72, 3.0s: Ballistic fountain plume)
  - `milestone_04_millstone_ricochet.png` (Frame 144, 6.0s: Cavern spreading past hearth)
  - `milestone_05_vault_dispersion.png` (Frame 240, 10.0s: Carpet of rolling balls)
  - `milestone_06_settled_aftermath.png` (Frame 360, 15.0s: Final settled aftermath)
